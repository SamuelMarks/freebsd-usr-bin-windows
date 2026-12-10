"""Read-only upstream FreeBSD version discovery and Git immutability verification.

Inspects ``../freebsd-src`` (``sys/sys/param.h`` ``__FreeBSD_version``), performs
read-only upstream source discovery, and enforces strict Git working-tree
immutability (``git status --porcelain``) with sanitized Git environment
variables so upstream ``freebsd-src`` remains 100% unmodified.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from scripts.errors import ErrorCode, FreeBsdPortError

LF: str = chr(10)

FREEBSD_VERSION_RE = re.compile(r"^\s*#\s*define\s+__FreeBSD_version\s+(\d+)", re.MULTILINE)

SOURCE_DISCOVERY_SUFFIXES: frozenset[str] = frozenset(
    {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".y", ".l"}
)

GIT_REPO_ENV_VARS: frozenset[str] = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_CONFIG",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_PARAMETERS",
        "GIT_DIR",
        "GIT_GRAFT_FILE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_NAMESPACE",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PREFIX",
        "GIT_REPLACE_REF_BASE",
        "GIT_SHALLOW_FILE",
        "GIT_SUPER_PREFIX",
        "GIT_WORK_TREE",
    }
)


def detect_freebsd_version(freebsd_src: Path) -> int | None:
    """Detect the integer ``__FreeBSD_version`` macro from ``sys/sys/param.h``.

    Args:
        freebsd_src: Root directory of upstream ``freebsd-src``.

    Returns:
        Integer ``__FreeBSD_version`` (e.g. ``1500068`` or ``1600031``), or
        ``None`` if ``sys/sys/param.h`` is absent or lacks the macro.
    """
    param_h = freebsd_src / "sys" / "sys" / "param.h"
    if not param_h.is_file():
        return None
    match = FREEBSD_VERSION_RE.search(param_h.read_text(encoding="utf-8", errors="surrogateescape"))
    return int(match.group(1)) if match is not None else None


def detect_freebsd_major(freebsd_src: Path) -> int | None:
    """Detect the upstream FreeBSD major version from ``sys/sys/param.h``.

    Args:
        freebsd_src: Root directory of upstream ``freebsd-src``.

    Returns:
        Integer major version (e.g. ``14``, ``15``, or ``16``), or ``None`` if
        unavailable.
    """
    version = detect_freebsd_version(freebsd_src)
    return version // 100000 if version is not None else None


def discover_upstream_sources(
    freebsd_src: Path,
    subdir: str = "usr.bin",
) -> tuple[Path, ...]:
    """Perform read-only discovery of C/C++/Yacc/Lex sources and headers under ``subdir``.

    Args:
        freebsd_src: Root directory of upstream ``../freebsd-src``.
        subdir: Relative subtree inside ``freebsd_src`` to scan (default ``"usr.bin"``).

    Returns:
        Sorted tuple of resolved ``Path`` objects matching ``SOURCE_DISCOVERY_SUFFIXES``.

    Raises:
        FreeBsdPortError: If ``freebsd_src`` or ``freebsd_src / subdir`` does not exist.
    """
    src_root = freebsd_src.resolve()
    if not src_root.is_dir():
        raise FreeBsdPortError(
            ErrorCode.SOURCE_TREE_NOT_FOUND,
            "Upstream freebsd-src directory not found",
            path=freebsd_src,
        )
    target_dir = (src_root / subdir).resolve()
    if not target_dir.is_dir():
        raise FreeBsdPortError(
            ErrorCode.SOURCE_TREE_NOT_FOUND,
            f"Upstream freebsd-src subdirectory not found ({subdir})",
            path=target_dir,
        )
    discovered = [
        cand.resolve()
        for cand in sorted(target_dir.rglob("*"))
        if cand.is_file() and cand.suffix in SOURCE_DISCOVERY_SUFFIXES
    ]
    return tuple(discovered)


def sanitized_git_env(base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return a copy of ``base_env`` with Git repository-local variables removed.

    Args:
        base_env: Optional source environment mapping (defaults to ``os.environ``).

    Returns:
        Sanitized environment dictionary safe for nested Git, CMake, and pytest calls.
    """
    clean_env = dict(os.environ if base_env is None else base_env)
    for git_var in GIT_REPO_ENV_VARS:
        clean_env.pop(git_var, None)
    return clean_env


def verify_upstream_clean(
    freebsd_src: Path,
    pathspecs: Sequence[str] = (),
) -> None:
    """Verify that ``freebsd_src`` has zero uncommitted edits or untracked files.

    Args:
        freebsd_src: Root path of ``../freebsd-src``.
        pathspecs: Optional ``git status`` pathspecs restricting inspection to
            specific subtrees or file globs; inspects the entire repository when
            empty.

    Raises:
        FreeBsdPortError: If ``freebsd_src`` does not exist or ``git status --porcelain``
            reports any modified or untracked files.
    """
    src_root = freebsd_src.resolve()
    if not src_root.is_dir():
        raise FreeBsdPortError(
            ErrorCode.SOURCE_TREE_NOT_FOUND,
            "Upstream freebsd-src directory not found",
            path=freebsd_src,
        )

    if not (src_root / ".git").exists():
        return

    clean_env = sanitized_git_env()
    git_cmd = ["git", "-C", str(src_root), "status", "--porcelain"]
    if pathspecs:
        git_cmd.extend(["--", *pathspecs])

    res = subprocess.run(
        git_cmd,
        capture_output=True,
        text=True,
        check=False,
        env=clean_env,
    )
    if res.returncode != 0 or res.stdout.strip():
        details = res.stdout.strip() or res.stderr.strip()
        raise FreeBsdPortError(
            ErrorCode.UPSTREAM_TREE_DIRTY,
            f"Upstream freebsd-src has modifications ({details})",
            path=src_root,
        )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for upstream ``freebsd-src`` immutability verification.

    Args:
        argv: Optional CLI argument sequence.

    Returns:
        Parsed ``argparse.Namespace``.
    """
    parser = argparse.ArgumentParser(
        description="Verify upstream freebsd-src Git immutability and detect __FreeBSD_version."
    )
    parser.add_argument(
        "--freebsd-src",
        type=Path,
        required=True,
        help="Path to upstream freebsd-src root directory.",
    )
    parser.add_argument(
        "--verify-clean",
        action="store_true",
        help="Assert git status --porcelain in freebsd-src is completely empty.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for ``scripts.stage_and_patch``.

    Args:
        argv: Optional CLI argument sequence.

    Returns:
        Exit status code (``0`` on clean/valid upstream tree, ``1`` on failure).
    """
    args = parse_args(argv)
    try:
        if args.verify_clean:
            verify_upstream_clean(args.freebsd_src)
        else:
            discover_upstream_sources(args.freebsd_src)
    except FreeBsdPortError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

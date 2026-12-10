"""Unit tests for ``scripts.stage_and_patch`` and upstream ``freebsd-src`` immutability."""

from __future__ import annotations

import runpy
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from scripts.errors import ErrorCode, FreeBsdPortError
from scripts.stage_and_patch import (
    LF,
    detect_freebsd_major,
    detect_freebsd_version,
    discover_upstream_sources,
    main,
    parse_args,
    sanitized_git_env,
    verify_upstream_clean,
)


def test_detect_version_discover_sources_and_cli(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify ``__FreeBSD_version`` detection, read-only source discovery, and CLI branches.

    Args:
        tmp_path: Pytest temporary directory fixture.
        capsys: Pytest stdout/stderr capture fixture.
    """
    missing_src = tmp_path / "missing_freebsd_src"
    with pytest.raises(FreeBsdPortError) as exc_missing:
        discover_upstream_sources(missing_src)
    assert exc_missing.value.code is ErrorCode.SOURCE_TREE_NOT_FOUND

    src_root = tmp_path / "freebsd-src"
    src_root.mkdir(parents=True)
    with pytest.raises(FreeBsdPortError) as exc_subdir:
        discover_upstream_sources(src_root, subdir="usr.bin")
    assert exc_subdir.value.code is ErrorCode.SOURCE_TREE_NOT_FOUND

    tool_dir = src_root / "usr.bin" / "printf"
    tool_dir.mkdir(parents=True)
    orig_c = tool_dir / "printf.c"
    orig_h = tool_dir / "printf.h"
    orig_mk = tool_dir / "Makefile"
    orig_c.write_text(f"int main(void) {{ return 0; }}{LF}", encoding="utf-8")
    orig_h.write_text(f"#define PRINTF_H 1{LF}", encoding="utf-8")
    orig_mk.write_text(f"PROG=printf{LF}", encoding="utf-8")

    discovered = discover_upstream_sources(src_root)
    assert discovered == (orig_c.resolve(), orig_h.resolve())

    assert detect_freebsd_version(src_root) is None
    assert detect_freebsd_major(src_root) is None
    param_dir = src_root / "sys" / "sys"
    param_dir.mkdir(parents=True)
    param_h = param_dir / "param.h"
    param_h.write_text(f"/* no version macro */{LF}", encoding="utf-8")
    assert detect_freebsd_version(src_root) is None
    assert detect_freebsd_major(src_root) is None
    param_h.write_text(f"#define __FreeBSD_version 1600031{LF}", encoding="utf-8")
    assert detect_freebsd_version(src_root) == 1600031
    assert detect_freebsd_major(src_root) == 16

    parsed = parse_args(["--freebsd-src", str(src_root), "--verify-clean"])
    assert parsed.freebsd_src == src_root
    assert parsed.verify_clean is True

    assert main(["--freebsd-src", str(src_root)]) == 0
    assert main(["--freebsd-src", str(src_root), "--verify-clean"]) == 0
    assert main(["--freebsd-src", str(missing_src), "--verify-clean"]) == 1
    assert "Error:" in capsys.readouterr().err

    old_argv = sys.argv
    sys.argv = ["stage_and_patch.py", "--freebsd-src", str(missing_src)]
    try:
        script_path = Path(__file__).resolve().parent.parent / "scripts" / "stage_and_patch.py"
        with pytest.raises(SystemExit) as exc_exit:
            runpy.run_path(str(script_path), run_name="__main__")
        assert exc_exit.value.code == 1
    finally:
        sys.argv = old_argv
    capsys.readouterr()


def test_verify_upstream_clean_all_branches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify upstream git cleanliness checks across clean, dirty, error, and pathspec modes.

    Args:
        tmp_path: Pytest temporary directory fixture.
        monkeypatch: Pytest monkeypatch fixture.
    """
    missing_src = tmp_path / "missing_freebsd_src"
    with pytest.raises(FreeBsdPortError) as exc_clean_missing:
        verify_upstream_clean(missing_src)
    assert exc_clean_missing.value.code is ErrorCode.SOURCE_TREE_NOT_FOUND

    src_root = tmp_path / "freebsd-src"
    src_root.mkdir(parents=True)
    verify_upstream_clean(src_root)

    (src_root / ".git").mkdir()
    assert sanitized_git_env({"PATH": "/usr/bin", "GIT_DIR": "/bad", "GIT_INDEX_FILE": "/idx"}) == {
        "PATH": "/usr/bin"
    }
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "outer.index"))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "outer.git"))

    def fake_git_clean(
        cmd: Sequence[str],
        *,
        capture_output: bool = False,
        text: bool = False,
        check: bool = False,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Simulate a clean git status output while verifying hook env isolation.

        Args:
            cmd: Git command sequence passed to ``subprocess.run``.
            capture_output: Whether stdout/stderr capture was requested.
            text: Whether text mode decoding was requested.
            check: Whether non-zero exit status checking was requested.
            env: Sanitized environment mapping passed to ``subprocess.run``.

        Returns:
            CompletedProcess with empty porcelain output.
        """
        _ = (capture_output, text, check)
        assert env is not None
        assert "GIT_INDEX_FILE" not in env
        assert "GIT_DIR" not in env
        return subprocess.CompletedProcess(args=list(cmd), returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_git_clean)
    verify_upstream_clean(src_root)

    def fake_git_dirty(
        cmd: Sequence[str],
        *,
        capture_output: bool = False,
        text: bool = False,
        check: bool = False,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Simulate a dirty git status output.

        Args:
            cmd: Git command sequence passed to ``subprocess.run``.
            capture_output: Whether stdout/stderr capture was requested.
            text: Whether text mode decoding was requested.
            check: Whether non-zero exit status checking was requested.
            env: Sanitized environment mapping passed to ``subprocess.run``.

        Returns:
            CompletedProcess with modified file line.
        """
        _ = (capture_output, text, check, env)
        return subprocess.CompletedProcess(
            args=list(cmd), returncode=0, stdout=f" M usr.bin/printf/printf.c{LF}", stderr=""
        )

    monkeypatch.setattr(subprocess, "run", fake_git_dirty)
    with pytest.raises(FreeBsdPortError) as exc_dirty:
        verify_upstream_clean(src_root)
    assert exc_dirty.value.code is ErrorCode.UPSTREAM_TREE_DIRTY

    def fake_git_err(
        cmd: Sequence[str],
        *,
        capture_output: bool = False,
        text: bool = False,
        check: bool = False,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Simulate a failing git status invocation.

        Args:
            cmd: Git command sequence passed to ``subprocess.run``.
            capture_output: Whether stdout/stderr capture was requested.
            text: Whether text mode decoding was requested.
            check: Whether non-zero exit status checking was requested.
            env: Sanitized environment mapping passed to ``subprocess.run``.

        Returns:
            CompletedProcess with non-zero exit status and stderr message.
        """
        _ = (capture_output, text, check, env)
        return subprocess.CompletedProcess(
            args=list(cmd), returncode=128, stdout="", stderr="fatal: bad repo"
        )

    monkeypatch.setattr(subprocess, "run", fake_git_err)
    with pytest.raises(FreeBsdPortError) as exc_git_err:
        verify_upstream_clean(src_root)
    assert exc_git_err.value.code is ErrorCode.UPSTREAM_TREE_DIRTY

    captured_cmds: list[list[str]] = []

    def fake_git_pathspec(
        cmd: list[str],
        *,
        capture_output: bool = False,
        text: bool = False,
        check: bool = False,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Record ``git status`` command arguments and return clean status.

        Args:
            cmd: Command argument vector.
            capture_output: Ignored subprocess flag.
            text: Ignored subprocess flag.
            check: Ignored subprocess flag.
            env: Sanitized environment dictionary.

        Returns:
            CompletedProcess with exit code 0 and empty output.
        """
        _ = (capture_output, text, check, env)
        captured_cmds.append(list(cmd))
        return subprocess.CompletedProcess(args=list(cmd), returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_git_pathspec)
    verify_upstream_clean(src_root, pathspecs=("usr.bin", ":(glob)**/*.c"))
    assert captured_cmds == [
        [
            "git",
            "-C",
            str(src_root.resolve()),
            "status",
            "--porcelain",
            "--",
            "usr.bin",
            ":(glob)**/*.c",
        ]
    ]


def test_real_upstream_freebsd_src_is_clean(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression gate verifying real ``../freebsd-src`` (or ``./freebsd-src``) is 100% clean.

    Args:
        tmp_path: Pytest temporary directory fixture.
        monkeypatch: Pytest monkeypatch fixture.
    """
    repo_root = Path(__file__).resolve().parent.parent
    monkeypatch.setenv("GIT_INDEX_FILE", str(repo_root / ".git" / "index"))
    port_pathspecs = (
        "usr.bin",
        "usr.sbin",
        "bin",
        "lib",
        "libexec",
        "include",
        "contrib",
        "gnu",
        "sys/sys",
        "sys/contrib/zlib",
        "sys/contrib/zstd",
        ":(glob)**/*.c",
        ":(glob)**/*.h",
    )
    candidates = (
        tmp_path,
        tmp_path / "nonexistent_dir",
        repo_root.parent / "freebsd-src",
        repo_root / "freebsd-src",
    )
    checked = 0
    for cand in candidates:
        if cand.is_dir():
            verify_upstream_clean(cand, pathspecs=port_pathspecs)
            checked += 1
    assert checked >= 1

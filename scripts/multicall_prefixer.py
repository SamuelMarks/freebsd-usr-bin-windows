"""Multi-file C symbol isolation via CMake/``cdd-c`` and multicall dispatcher generator.

Delegates out-of-tree C source and local header symbol isolation and ``_sym_prefix``
header emission to ``cmake/FreeBsdCodegenHeaders.cmake`` (backed by
``cdd-c-transform --multicall-prefix --multicall-rename-statics --rename-main``)
and generates ``src/freebsd_multicall_main.c`` resetting ``optind = 1``,
``optreset = 1`` (when available), and ``errno = 0`` prior to dispatch.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from scripts.errors import ErrorCode, FreeBsdPortError

LF: str = chr(10)
BS: str = chr(92)

CODEGEN_HEADERS_CMAKE: Path = (
    Path(__file__).resolve().parent.parent / "cmake" / "FreeBsdCodegenHeaders.cmake"
)


def sanitize_applet_id(name: str) -> str:
    """Convert an applet binary name into a valid lowercase C identifier stem.

    Args:
        name: Raw applet name (e.g. ``ssh-copy-id`` or ``locate.bigram``).

    Returns:
        Sanitized C identifier stem (e.g. ``ssh_copy_id`` or ``locate_bigram``).

    Raises:
        FreeBsdPortError: If ``name`` produces an empty identifier.
    """
    mapped = "".join(
        ch if (ch.isascii() and (ch.isalnum() or ch == "_")) else "_" for ch in name.strip().lower()
    ).strip("_")
    if not mapped:
        raise FreeBsdPortError(
            ErrorCode.CODEGEN_FAILURE,
            f"Applet name cannot be sanitized to a C identifier: {name!r}",
        )
    if mapped[0].isdigit():
        return f"app_{mapped}"
    return mapped


def stage_multicall_applet(
    prog: str,
    c_sources: Sequence[Path],
    out_dir: Path,
    *,
    cmake_bin: str | None = None,
) -> tuple[Path, tuple[Path, ...]]:
    """Stage all C files (and local headers) of ``prog`` via CMake + ``cdd-c-transform``.

    Args:
        prog: Binary name (e.g. ``sed``, ``printf``).
        c_sources: Sequence of resolved ``.c`` files for ``prog``.
        out_dir: Destination ``applets/`` directory.
        cmake_bin: Optional explicit ``cmake`` executable path.

    Returns:
        Tuple of ``(sym_prefix_header_path, staged_c_source_paths)``.

    Raises:
        FreeBsdPortError: If ``c_sources`` is empty, ``cmake`` is missing, or
            the CMake/``cdd-c`` transform fails.
    """
    valid_sources = [p.resolve() for p in c_sources if p.is_file()]
    if not valid_sources:
        raise FreeBsdPortError(
            ErrorCode.SOURCE_TREE_NOT_FOUND,
            f"No existing C sources provided for multicall applet {prog!r}",
        )

    resolved_cmake = cmake_bin if cmake_bin is not None else shutil.which("cmake")
    if resolved_cmake is None:
        raise FreeBsdPortError(
            ErrorCode.CODEGEN_FAILURE,
            "cmake executable not found on PATH for multicall applet staging",
        )

    applet_id = sanitize_applet_id(prog)
    applet_dir = (out_dir / applet_id).resolve()
    applet_dir.mkdir(parents=True, exist_ok=True)

    common_root = Path(os.path.commonpath([str(p.parent) for p in valid_sources])).resolve()
    sources_arg = ";".join(p.as_posix() for p in valid_sources)

    res = subprocess.run(
        [
            resolved_cmake,
            "-DFREEBSD_CODEGEN_ACTION=stage_multicall_applet",
            f"-DFREEBSD_APPLET_ID={applet_id}",
            f"-DFREEBSD_ROOT_DIR={common_root.as_posix()}",
            f"-DFREEBSD_OUT_DIR={applet_dir.as_posix()}",
            f"-DFREEBSD_SOURCES={sources_arg}",
            "-P",
            str(CODEGEN_HEADERS_CMAKE),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise FreeBsdPortError(
            ErrorCode.CODEGEN_FAILURE,
            f"CMake stage_multicall_applet failed for {prog!r}: {res.stderr.strip()}",
            path=CODEGEN_HEADERS_CMAKE,
        )

    sym_hdr = (applet_dir / f"{applet_id}_sym_prefix.h").resolve()
    staged_c = tuple((applet_dir / p.relative_to(common_root)).resolve() for p in valid_sources)
    return sym_hdr, staged_c


def generate_multicall_dispatcher_c(
    applet_progs: Sequence[str],
    alias_links: Mapping[str, str] | None = None,
    total_entries: int = 280,
) -> str:
    """Generate ``freebsd_multicall_main.c`` with ``optind`` / ``optreset`` / ``errno`` reset.

    Args:
        applet_progs: Sequence of primary applet names linked into the multicall binary.
        alias_links: Optional mapping from alias name (e.g. ``gunzip``) to primary ``prog``.
        total_entries: Total audited ``usr.bin`` entry count reported by ``--version``.

    Returns:
        Complete C89 source text for ``freebsd_multicall_main.c``.
    """
    unique_progs = sorted(dict.fromkeys(applet_progs))
    links_map = dict(alias_links) if alias_links is not None else {}

    lines = [
        "#include <errno.h>",
        "#include <stdio.h>",
        "#include <stdlib.h>",
        "#include <string.h>",
        "#if !defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__)",
        "#include <unistd.h>",
        "#else",
        "extern int optind;",
        "#endif",
        "#if defined(__FreeBSD__) || defined(__APPLE__)",
        "extern int optreset;",
        "#endif",
        "",
    ]

    for prog in unique_progs:
        aid = sanitize_applet_id(prog)
        lines.append(f"int fbsd_{aid}_main(int argc, char *argv[]);")

    lines.extend(
        [
            "",
            "typedef int (*fbsd_applet_fn)(int, char **);",
            "typedef struct fbsd_applet_entry {",
            "    const char *name;",
            "    fbsd_applet_fn fn;",
            "} fbsd_applet_entry_t;",
            "",
            "static const fbsd_applet_entry_t g_applets[] = {",
        ]
    )
    for prog in unique_progs:
        aid = sanitize_applet_id(prog)
        lines.append(f'    {{ "{prog}", fbsd_{aid}_main }},')
    for alias, target in sorted(links_map.items()):
        if target in unique_progs and alias not in unique_progs:
            aid = sanitize_applet_id(target)
            lines.append(f'    {{ "{alias}", fbsd_{aid}_main }},')
    lines.extend(
        [
            "    { NULL, NULL }",
            "};",
            "",
            "static const char *strip_exe_basename(const char *argv0, char *buf, size_t bsz) {",
            "    const char *slash = strrchr(argv0, '/');",
            f"    const char *bslash = strrchr(argv0, '{BS}{BS}');",
            "    const char *base = argv0;",
            "    size_t len;",
            "    if (slash != NULL && slash + 1 > base) base = slash + 1;",
            "    if (bslash != NULL && bslash + 1 > base) base = bslash + 1;",
            "    len = strlen(base);",
            "    if (len >= bsz) len = bsz - 1;",
            "    memcpy(buf, base, len);",
            f"    buf[len] = '{BS}0';",
            "    if (len > 4 && (",
            '        strcmp(buf + len - 4, ".exe") == 0 || strcmp(buf + len - 4, ".EXE") == 0',
            "    )) {",
            f"        buf[len - 4] = '{BS}0';",
            "    }",
            "    return buf;",
            "}",
            "",
            "static int dispatch_applet(const char *name, int argc, char *argv[]) {",
            "    size_t i;",
            "    for (i = 0; g_applets[i].name != NULL; i++) {",
            "        if (strcmp(g_applets[i].name, name) == 0) {",
            "            errno = 0;",
            "            optind = 1;",
            "#if defined(__FreeBSD__) || defined(__APPLE__)",
            "            optreset = 1;",
            "#endif",
            "            return g_applets[i].fn(argc, argv);",
            "        }",
            "    }",
            "    return -1;",
            "}",
            "",
            "int main(int argc, char *argv[]) {",
            "    char prog_buf[256];",
            (
                "    const char *invoked = (argc > 0 && argv[0] != NULL) "
                '? argv[0] : "freebsd-usr-bin";'
            ),
            "    const char *base = strip_exe_basename(invoked, prog_buf, sizeof(prog_buf));",
            "    int rc;",
            '    if (strcmp(base, "freebsd-usr-bin") != 0 && strcmp(base, "FREEBSD-") != 0) {',
            "        rc = dispatch_applet(base, argc, argv);",
            "        if (rc != -1) return rc;",
            "    }",
            '    if (argc < 2 || strcmp(argv[1], "--help") == 0 || strcmp(argv[1], "-h") == 0) {',
            (
                f'        printf("usage: freebsd-usr-bin '
                f'[--list | --version] <applet> [args...]{BS}n");'
            ),
            "        return (argc < 2) ? 1 : 0;",
            "    }",
            '    if (strcmp(argv[1], "--version") == 0) {',
            (f'        printf("freebsd-usr-bin 15.0.0 ({total_entries} entries audited){BS}n");'),
            "        return 0;",
            "    }",
            '    if (strcmp(argv[1], "--list") == 0) {',
            "        size_t i;",
            "        for (i = 0; g_applets[i].name != NULL; i++) {",
            f'            printf("%s{BS}n", g_applets[i].name);',
            "        }",
            "        return 0;",
            "    }",
            "    rc = dispatch_applet(argv[1], argc - 1, argv + 1);",
            "    if (rc == -1) {",
            f'        fprintf(stderr, "freebsd-usr-bin: unknown applet: %s{BS}n", argv[1]);',
            "        return 127;",
            "    }",
            "    return rc;",
            "}",
            "",
        ]
    )
    return LF.join(lines)

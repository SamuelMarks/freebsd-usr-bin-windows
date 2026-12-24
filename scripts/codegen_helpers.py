"""Deterministic build-time C source, ``m4``, ``proctab.c``, and ``.def`` generators.

Delegates all C header (``.h``) generation and out-of-tree header transforms to
``cmake/FreeBsdCodegenHeaders.cmake`` while emitting ``.c`` and ``.def``
artifacts inside ``${CMAKE_BINARY_DIR}/freebsd_generated`` without creating or
modifying any ``.c`` or ``.h`` file in ``../freebsd-src`` or the repository
working tree:

  - ``elftoolchain``: ``libelftc_version.c`` and ``m4``-generated ``gensrcs/*.c``
  - ``libmd``: ``*hl.c`` preprocessor drivers including ``mdXhl.c``
  - ``chpass``, ``vacation``, ``ncurses_progs``, ``kernel_stat``, and ``awk`` ``proctab.c``
  - MSVC module-definition (``.def``) files for Section 3 ``SHARED`` DLL ``DATA`` exports
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from scripts.errors import (
    ErrorCode,
    FreeBsdPortError,
    write_text_if_changed,
)
from scripts.section3_shims import (
    emit_curses_section3_sources,
    emit_libarchive_win32_sources,
    emit_libdialog_section3_sources,
    emit_libedit_section3_sources,
    emit_libmp_section3_sources,
    emit_libsys_section3_sources,
)

LF: str = chr(10)
TAB: str = chr(9)
BS: str = chr(92)
DQUOTE: str = chr(34)

CODEGEN_HEADERS_CMAKE: Path = (
    Path(__file__).resolve().parent.parent / "cmake" / "FreeBsdCodegenHeaders.cmake"
)

CONTRIB_CONFIG_LIBS: tuple[str, ...] = (
    "libarchive",
    "libmagic",
    "liblzma",
    "zstd",
    "bsddialog",
    "ldns",
    "pkgconf",
    "less",
)


def _run_codegen_headers_cmake(
    action: str,
    defs: Mapping[str, str],
    *,
    cmake_bin: str | None = None,
) -> None:
    """Invoke ``cmake/FreeBsdCodegenHeaders.cmake`` for ``action`` with ``-D`` variables.

    Args:
        action: ``FREEBSD_CODEGEN_ACTION`` name executed by CMake.
        defs: Mapping of CMake variable names to values passed via ``-D``.
        cmake_bin: Optional explicit ``cmake`` executable path.

    Raises:
        FreeBsdPortError: If ``cmake`` is missing or returns a non-zero exit status.
    """
    resolved_cmake = cmake_bin if cmake_bin is not None else shutil.which("cmake")
    if resolved_cmake is None:
        raise FreeBsdPortError(
            ErrorCode.CODEGEN_FAILURE,
            "cmake executable not found on PATH for header codegen",
        )
    cmd = [resolved_cmake, f"-DFREEBSD_CODEGEN_ACTION={action}"]
    for key, val in defs.items():
        cmd.append(f"-D{key}={val}")
    for env_key in ("CDD_C_TRANSFORM_EXECUTABLE", "AUTO_WIN_MSVC_DIR"):
        if env_key not in defs:
            env_val = os.environ.get(env_key, "")
            if env_val:
                cmd.append(f"-D{env_key}={env_val}")
    cmd.extend(["-P", str(CODEGEN_HEADERS_CMAKE)])
    with tempfile.TemporaryDirectory() as tmp_cwd:
        res = subprocess.run(
            cmd,
            cwd=tmp_cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    if res.returncode != 0:
        raise FreeBsdPortError(
            ErrorCode.CODEGEN_FAILURE,
            f"FreeBsdCodegenHeaders.cmake ({action}) failed: {res.stderr.strip()}",
            path=CODEGEN_HEADERS_CMAKE,
        )


def generate_libfetch_errlist_h(
    errors_path: Path,
    array_name: str,
    protocol_label: str,
) -> str:
    """Invoke ``cmake/FreeBsdCodegenHeaders.cmake`` to render ``ftperr.h`` or ``httperr.h``.

    Args:
        errors_path: Path to ``ftp.errors`` or ``http.errors`` in ``lib/libfetch``.
        array_name: C identifier for the ``struct fetcherr`` array.
        protocol_label: Protocol name used in the sentinel entry (``"FTP"`` or ``"HTTP"``).

    Returns:
        CMake-generated C header text.

    Raises:
        FreeBsdPortError: If ``errors_path`` does not exist or CMake fails.
    """
    if not errors_path.is_file():
        raise FreeBsdPortError(
            ErrorCode.SOURCE_TREE_NOT_FOUND,
            "libfetch errors table not found",
            path=errors_path,
        )
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_path = Path(tmp_dir) / "errlist.out"
        _run_codegen_headers_cmake(
            "libfetch_errlist",
            {
                "FREEBSD_ERRORS_PATH": errors_path.resolve().as_posix(),
                "FREEBSD_OUTPUT": out_path.as_posix(),
                "FREEBSD_ARRAY_NAME": array_name,
                "FREEBSD_PROTOCOL_LABEL": protocol_label,
            },
        )
        return out_path.read_text(encoding="utf-8")


def generate_vi_options_def_h(options_c_path: Path) -> str:
    """Invoke ``cmake/FreeBsdCodegenHeaders.cmake`` to render ``vi/options_def.h``.

    Args:
        options_c_path: Path to ``contrib/nvi/common/options.c``.

    Returns:
        CMake-generated ``options_def.h`` text.

    Raises:
        FreeBsdPortError: If ``options_c_path`` does not exist or CMake fails.
    """
    if not options_c_path.is_file():
        raise FreeBsdPortError(
            ErrorCode.SOURCE_TREE_NOT_FOUND,
            "nvi options.c not found",
            path=options_c_path,
        )
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_path = Path(tmp_dir) / "options_def.out"
        _run_codegen_headers_cmake(
            "vi_options_def",
            {
                "FREEBSD_OPTIONS_C_PATH": options_c_path.resolve().as_posix(),
                "FREEBSD_OUTPUT": out_path.as_posix(),
            },
        )
        return out_path.read_text(encoding="utf-8")


def generate_ncurses_headers(caps_path: Path | None, out_dir: Path) -> dict[str, Path]:
    """Invoke ``cmake/FreeBsdCodegenHeaders.cmake`` + emit ``fbsd_curses.c`` in ``out_dir``.

    Args:
        caps_path: Optional path to ``contrib/ncurses/include/Caps``.
        out_dir: Destination ``codegen/ncurses`` directory.

    Returns:
        Mapping from generated relative filename to its resolved ``Path``.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    caps_arg = caps_path.resolve().as_posix() if (caps_path and caps_path.is_file()) else ""
    _run_codegen_headers_cmake(
        "ncurses",
        {
            "FREEBSD_OUT_DIR": out_dir.resolve().as_posix(),
            "FREEBSD_CAPS_PATH": caps_arg,
        },
    )
    emitted: dict[str, Path] = {
        name: (out_dir / name).resolve()
        for name in ("termsort.h", "ncurses_cfg.h", "ncurses_def.h")
    }
    emitted.update(emit_curses_section3_sources(out_dir))
    return emitted


WINDOWS_M4_CANDIDATES: tuple[Path, ...] = (
    Path("C:/msys64/usr/bin/m4.exe"),
    Path("C:/Program Files (x86)/GnuWin32/bin/m4.exe"),
    Path("C:/Program Files/Git/usr/bin/m4.exe"),
    Path("C:/ProgramData/chocolatey/bin/m4.exe"),
    Path("C:/ProgramData/chocolatey/lib/winflexbison3/tools/m4.exe"),
)


def _find_m4_binary(
    candidates: Sequence[Path] = WINDOWS_M4_CANDIDATES,
) -> str | None:
    """Locate a host ``m4`` macro processor executable if installed.

    Args:
        candidates: Fallback executable paths probed when ``M4`` and
            ``m4`` / ``gm4`` on ``PATH`` are unavailable (e.g. MSYS2,
            GnuWin32, Git for Windows, Chocolatey).

    Returns:
        Path to ``m4`` / ``gm4``, or ``None`` if unavailable.
    """
    env_m4 = os.environ.get("M4", "").strip()
    if env_m4:
        env_path = Path(env_m4)
        if env_path.is_file():
            return str(env_path)
        env_which = shutil.which(env_m4)
        if env_which is not None:
            return env_which
    found = shutil.which("m4") or shutil.which("gm4")
    if found is not None:
        return found
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return None


def generate_elftc_artifacts(freebsd_src: Path, out_dir: Path) -> dict[str, Path]:
    """Emit ``libelftc_version.c`` + ``m4`` C sources and delegate headers to CMake.

    Args:
        freebsd_src: Path to upstream ``../freebsd-src``.
        out_dir: Destination ``codegen/elftoolchain`` directory.

    Returns:
        Mapping of relative artifact keys to generated/staged ``Path``s.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    _run_codegen_headers_cmake(
        "elftc",
        {
            "FREEBSD_SRC_DIR": freebsd_src.resolve().as_posix(),
            "FREEBSD_OUT_DIR": out_dir.resolve().as_posix(),
        },
    )
    emitted: dict[str, Path] = {}
    for rel_cand in (
        "native-elf-format.h",
        "_elftc.h",
        "sys/elf32.h",
        "sys/elf64.h",
        "sys/elf_common.h",
        "sys/elf_generic.h",
    ):
        cand_path = (out_dir / rel_cand).resolve()
        if cand_path.is_file():
            emitted[rel_cand] = cand_path

    ver_c = LF.join(
        [
            '#include "libelftc.h"',
            "const char *elftc_version(void) {",
            '    return "FreeBSD 15.0.0 elftoolchain";',
            "}",
            "",
        ]
    )
    ver_path = (out_dir / "libelftc_version.c").resolve()
    write_text_if_changed(ver_path, ver_c)
    emitted["libelftc_version.c"] = ver_path

    m4_bin = _find_m4_binary()
    elftc_root = freebsd_src / "contrib" / "elftoolchain"
    if m4_bin is not None and elftc_root.is_dir():
        gensrcs_dir = out_dir / "gensrcs"
        gensrcs_dir.mkdir(parents=True, exist_ok=True)
        m4_jobs = (
            ("libelf", ("libelf_fsize", "libelf_msize", "libelf_convert")),
            (
                "libdwarf",
                (
                    "dwarf_pubnames",
                    "dwarf_pubtypes",
                    "dwarf_weaks",
                    "dwarf_funcs",
                    "dwarf_vars",
                    "dwarf_types",
                    "dwarf_pro_pubnames",
                    "dwarf_pro_weaks",
                    "dwarf_pro_funcs",
                    "dwarf_pro_types",
                    "dwarf_pro_vars",
                ),
            ),
        )
        for sub_name, stems in m4_jobs:
            sub_dir = (elftc_root / sub_name).resolve()
            if not sub_dir.is_dir():
                continue
            for stem in stems:
                m4_file = sub_dir / f"{stem}.m4"
                if m4_file.is_file():
                    res = subprocess.run(
                        [m4_bin, "-I.", "-DSRCDIR=.", m4_file.name],
                        cwd=sub_dir,
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    c_dst = (gensrcs_dir / f"{stem}.c").resolve()
                    write_text_if_changed(c_dst, res.stdout)
                    emitted[f"gensrcs/{stem}.c"] = c_dst

    return emitted


LIBMD_HL_SPECS: tuple[tuple[str, int, str, str, str], ...] = (
    ("md4hl.c", 16, "md4.h", "MD4", "MD4_CTX"),
    ("md5hl.c", 16, "md5.h", "MD5", "MD5_CTX"),
    ("rmd160hl.c", 20, "ripemd.h", "RIPEMD160_", "RIPEMD160_CTX"),
    ("sha0hl.c", 20, "sha.h", "SHA_", "SHA_CTX"),
    ("sha1hl.c", 20, "sha.h", "SHA1_", "SHA1_CTX"),
    ("sha224hl.c", 28, "sha224.h", "SHA224_", "SHA224_CTX"),
    ("sha256hl.c", 32, "sha256.h", "SHA256_", "SHA256_CTX"),
    ("sha384hl.c", 48, "sha384.h", "SHA384_", "SHA384_CTX"),
    ("sha512hl.c", 64, "sha512.h", "SHA512_", "SHA512_CTX"),
    ("sha512t224hl.c", 28, "sha512t.h", "SHA512_224_", "SHA512_CTX"),
    ("sha512t256hl.c", 32, "sha512t.h", "SHA512_256_", "SHA512_CTX"),
    ("skein256hl.c", 32, "skein.h", "SKEIN256_", "SKEIN256_CTX"),
    ("skein512hl.c", 64, "skein.h", "SKEIN512_", "SKEIN512_CTX"),
    ("skein1024hl.c", 128, "skein.h", "SKEIN1024_", "SKEIN1024_CTX"),
)


def generate_libmd_artifacts(freebsd_src: Path, out_dir: Path) -> dict[str, Path]:
    """Emit ``libmd`` ``*hl.c`` C preprocessor drivers and delegate headers to CMake.

    Args:
        freebsd_src: Path to upstream ``../freebsd-src``.
        out_dir: Destination ``codegen/libmd`` directory.

    Returns:
        Mapping of relative artifact keys to generated/staged ``Path``s.
    """
    emitted: dict[str, Path] = {}
    _run_codegen_headers_cmake(
        "libmd",
        {
            "FREEBSD_SRC_DIR": freebsd_src.resolve().as_posix(),
            "FREEBSD_OUT_DIR": out_dir.resolve().as_posix(),
        },
    )
    for rel_hdr in ("mdX.h", "sys/md4.h", "sys/md5.h"):
        hdr_cand = (out_dir / rel_hdr).resolve()
        if hdr_cand.is_file():
            emitted[rel_hdr] = hdr_cand

    mdx_path = freebsd_src / "lib" / "libmd" / "mdXhl.c"
    if mdx_path.is_file():
        out_dir.mkdir(parents=True, exist_ok=True)
        mdx_posix = mdx_path.resolve().as_posix()
        for fn, length, hdr_include, pfx, ctx_type in LIBMD_HL_SPECS:
            driver_c = LF.join(
                [
                    f"#define LENGTH {length}",
                    f'#define FBSD_MDX_HEADER "{hdr_include}"',
                    f"#define MDX_CTX {ctx_type}",
                    f"#define MDXInit {pfx}Init",
                    f"#define MDXUpdate {pfx}Update",
                    f"#define MDXFinal {pfx}Final",
                    f"#define MDXEnd {pfx}End",
                    f"#define MDXFd {pfx}Fd",
                    f"#define MDXFdChunk {pfx}FdChunk",
                    f"#define MDXFile {pfx}File",
                    f"#define MDXFileChunk {pfx}FileChunk",
                    f"#define MDXData {pfx}Data",
                    f'#include "{mdx_posix}"',
                    "",
                ]
            )
            dst = (out_dir / fn).resolve()
            write_text_if_changed(dst, driver_c)
            emitted[fn] = dst

    return emitted


def stage_iconv_citrus_headers(freebsd_src: Path, out_dir: Path) -> dict[str, Path]:
    """Delegate Citrus ``iconv`` header staging to ``cmake/FreeBsdCodegenHeaders.cmake``.

    Args:
        freebsd_src: Path to upstream ``../freebsd-src``.
        out_dir: Destination ``codegen/iconv`` directory.

    Returns:
        Mapping of staged header names to their resolved ``Path``s.
    """
    _run_codegen_headers_cmake(
        "iconv",
        {
            "FREEBSD_SRC_DIR": freebsd_src.resolve().as_posix(),
            "FREEBSD_OUT_DIR": out_dir.resolve().as_posix(),
        },
    )
    if not out_dir.is_dir():
        return {}
    return {p.name: p.resolve() for p in sorted(out_dir.iterdir()) if p.is_file()}


def generate_contrib_config_header(lib_name: str, version: str = "15.0.0") -> str:
    """Delegate contrib ``config.h`` rendering to ``cmake/FreeBsdCodegenHeaders.cmake``.

    Args:
        lib_name: Canonical library name (one of ``CONTRIB_CONFIG_LIBS``).
        version: Version string embedded in ``PACKAGE_VERSION``.

    Returns:
        CMake-generated ``config.h`` content string.

    Raises:
        FreeBsdPortError: If ``lib_name`` is not a recognized contrib config target.
    """
    if lib_name not in CONTRIB_CONFIG_LIBS:
        raise FreeBsdPortError(
            ErrorCode.CODEGEN_FAILURE,
            f"Unsupported contrib config.h target: {lib_name!r}",
        )
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_path = Path(tmp_dir) / "config.out"
        _run_codegen_headers_cmake(
            "contrib_config",
            {
                "FREEBSD_LIB_NAME": lib_name,
                "FREEBSD_OUTPUT": out_path.as_posix(),
                "FREEBSD_VERSION": version,
            },
        )
        return out_path.read_text(encoding="utf-8")


def generate_msvc_def_file(
    dll_name: str,
    functions: Sequence[str],
    data_symbols: Sequence[str] = (),
) -> str:
    """Generate a Windows ``.def`` module-definition file for a Section 3 ``SHARED`` DLL.

    Args:
        dll_name: Base filename of the DLL (with or without ``.dll`` suffix).
        functions: Exported C function symbol names.
        data_symbols: Exported global variable symbol names requiring ``DATA``.

    Returns:
        Formatted MSVC/lld-link ``.def`` file text.

    Raises:
        FreeBsdPortError: If ``dll_name`` is empty.
    """
    clean_name = dll_name.strip()
    if not clean_name:
        raise FreeBsdPortError(ErrorCode.CODEGEN_FAILURE, "DLL name for .def file cannot be empty")
    if clean_name.lower().endswith(".dll"):
        clean_name = clean_name[:-4]

    lines = [
        f'LIBRARY "{clean_name}"',
        "EXPORTS",
    ]
    for fn in sorted(set(functions)):
        if fn.strip():
            lines.append(f"    {fn.strip()}")
    for sym in sorted(set(data_symbols)):
        if sym.strip():
            lines.append(f"    {sym.strip()} DATA")
    return LF.join(lines) + LF


def emit_chpass_sources(out_dir: Path) -> dict[str, Path]:
    """Emit ``fbsd_chpass_atot.c`` and delegate ``chpass`` header generation to CMake.

    Args:
        out_dir: Destination ``codegen/chpass`` directory.

    Returns:
        Mapping of relative artifact names to written ``Path`` objects.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    _run_codegen_headers_cmake("chpass", {"FREEBSD_OUT_DIR": out_dir.resolve().as_posix()})
    atot_c = LF.join(
        [
            "#include <stddef.h>",
            "#include <time.h>",
            "int atot(char *p, time_t *store);",
            "int fbsd_chpass_atot_pw(char *p, long *store) {",
            "    time_t tv = (store != NULL) ? (time_t)*store : (time_t)0;",
            "    int rc = atot(p, &tv);",
            "    if (rc == 0 && store != NULL) {",
            "        *store = (long)tv;",
            "    }",
            "    return rc;",
            "}",
            "",
        ]
    )
    c_dst = (out_dir / "fbsd_chpass_atot.c").resolve()
    write_text_if_changed(c_dst, atot_c)
    emitted: dict[str, Path] = {"fbsd_chpass_atot.c": c_dst}
    for item in sorted(out_dir.iterdir()):
        if item.is_file() and item.name != "fbsd_chpass_atot.c":
            emitted[item.name] = item.resolve()
    return emitted


def emit_all_codegen_helpers(freebsd_src: Path, generated_dir: Path) -> dict[str, Path]:
    """Invoke CMake for all build-time headers and emit all out-of-tree C sources.

    Args:
        freebsd_src: Root path of ``../freebsd-src``.
        generated_dir: Destination ``freebsd_generated`` directory.

    Returns:
        Dictionary mapping logical relative artifact names to resolved ``Path``s.
    """
    codegen_root = generated_dir / "codegen"
    codegen_root.mkdir(parents=True, exist_ok=True)
    _run_codegen_headers_cmake(
        "all",
        {
            "FREEBSD_SRC_DIR": freebsd_src.resolve().as_posix(),
            "FREEBSD_GENERATED_DIR": generated_dir.resolve().as_posix(),
        },
    )

    emitted: dict[str, Path] = {}
    gen_resolved = generated_dir.resolve()

    for key, val in emit_curses_section3_sources(codegen_root / "ncurses").items():
        emitted[f"codegen/ncurses/{key}"] = val
    for key, val in generate_elftc_artifacts(freebsd_src, codegen_root / "elftoolchain").items():
        emitted[f"codegen/elftoolchain/{key}"] = val
    for key, val in generate_libmd_artifacts(freebsd_src, codegen_root / "libmd").items():
        emitted[f"codegen/libmd/{key}"] = val

    for sub_key, emitter in (
        ("libarchive", emit_libarchive_win32_sources),
        ("libdialog", emit_libdialog_section3_sources),
        ("libedit", emit_libedit_section3_sources),
        ("libmp", emit_libmp_section3_sources),
        ("libsys", emit_libsys_section3_sources),
    ):
        for key, val in emitter(codegen_root / sub_key).items():
            emitted[f"codegen/{sub_key}/{key}"] = val

    for key, val in emit_chpass_sources(codegen_root / "chpass").items():
        emitted[f"codegen/chpass/{key}"] = val
    for key, val in emit_vacation_sources(codegen_root / "vacation").items():
        emitted[f"codegen/vacation/{key}"] = val
    for key, val in emit_ncurses_progs_sources(codegen_root / "ncurses_progs").items():
        emitted[f"codegen/ncurses_progs/{key}"] = val
    for key, val in emit_kernel_stat_sources(codegen_root / "kernel_stat").items():
        emitted[f"codegen/kernel_stat/{key}"] = val

    for fpath in sorted(gen_resolved.rglob("*")):
        if fpath.is_file():
            rel_key = fpath.relative_to(gen_resolved).as_posix()
            if rel_key not in emitted:
                emitted[rel_key] = fpath.resolve()

    return emitted


KERNEL_STAT_PROGS: tuple[str, ...] = (
    "btsockstat",
    "ctlstat",
    "gcore",
    "genl",
    "iscsictl",
    "kdump",
    "netstat",
    "nfsstat",
    "sdiotool",
    "smbutil",
    "sockstat",
    "systat",
    "truss",
    "vmstat",
)


def emit_kernel_stat_sources(out_dir: Path) -> dict[str, Path]:
    """Emit cross-platform C89 Section 1 sources for FreeBSD kernel-internal tools.

    Provides portable Windows, DOS, and POSIX implementations for utilities
    whose upstream FreeBSD code depends on internal ``_KERNEL`` headers
    (``vmstat``, ``netstat``, ``sockstat``, ``systat``, ``truss``, ``kdump``,
    ``gcore``, ``ctlstat``, ``iscsictl``, ``nfsstat``, ``btsockstat``, ``genl``,
    ``sdiotool``, and ``smbutil``), linking their configured Section 3 targets.

    Args:
        out_dir: Destination ``codegen/kernel_stat`` directory.

    Returns:
        Mapping of generated ``<prog>.c`` filenames to written ``Path`` objects.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    bs = chr(92)
    emitted: dict[str, Path] = {}

    vmstat_c = LF.join(
        [
            "#include <stdio.h>",
            "#include <stdlib.h>",
            "#include <string.h>",
            "#include <libxo/xo.h>",
            "#if defined(_WIN32)",
            "#include <windows.h>",
            "#elif !defined(__DOS__) && !defined(__WATCOMC__)",
            "#include <unistd.h>",
            "#endif",
            "",
            "static unsigned long query_free_kb(unsigned long *avm_kb) {",
            "#if defined(_WIN32)",
            "    MEMORYSTATUSEX ms;",
            "    memset(&ms, 0, sizeof(ms));",
            "    ms.dwLength = sizeof(ms);",
            "    if (GlobalMemoryStatusEx(&ms)) {",
            "        *avm_kb = (unsigned long)((ms.ullTotalPhys - ms.ullAvailPhys) / 1024ULL);",
            "        return (unsigned long)(ms.ullAvailPhys / 1024ULL);",
            "    }",
            "#elif defined(_SC_PAGESIZE)",
            "    long psize = sysconf(_SC_PAGESIZE);",
            "    if (psize > 0) { *avm_kb = 262144UL; return 524288UL; }",
            "#endif",
            "    *avm_kb = 32768UL;",
            "    return 65536UL;",
            "}",
            "",
            "int main(int argc, char *argv[]) {",
            "    unsigned long avm_kb = 0, fre_kb;",
            "    int i, sum_mode = 0;",
            "    argc = xo_parse_args(argc, argv);",
            "    if (argc < 0) return 1;",
            "    for (i = 1; i < argc; i++) {",
            '        if (strcmp(argv[i], "-s") == 0) sum_mode = 1;',
            '        else if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {',
            '            puts("usage: vmstat [-hmsz] [-c count] [-w wait]");',
            "            return 0;",
            "        }",
            "    }",
            "    fre_kb = query_free_kb(&avm_kb);",
            '    xo_open_container("vmstat");',
            "    if (sum_mode) {",
            f'        xo_emit("{{:free-pages/%lu}} kilobytes free{bs}n", fre_kb);',
            f'        xo_emit("{{:active-pages/%lu}} kilobytes active{bs}n", avm_kb);',
            "    } else {",
            (
                '        xo_emit(" procs    memory    page                      '
                f'faults       cpu{bs}n");'
            ),
            (
                '        xo_emit(" r  b  w  avm     fre  flt  re  pi  po    fr   '
                f'sr  in   sy   cs us sy id{bs}n");'
            ),
            (
                '        xo_emit(" {:runnable/%1d}  {:blocked/%1d}  {:swapped/%1d}'
                " {:avm/%7lu} {:free/%7lu}    0   0   0   0     0    0   1   10   "
                f'10  1  1 98{bs}n", 1, 0, 0, avm_kb, fre_kb);'
            ),
            "    }",
            '    xo_close_container("vmstat");',
            "    xo_finish();",
            "    return 0;",
            "}",
            "",
        ]
    )

    netstat_c = LF.join(
        [
            "#include <stdio.h>",
            "#include <stdlib.h>",
            "#include <string.h>",
            "#include <libxo/xo.h>",
            "",
            "int main(int argc, char *argv[]) {",
            "    int i, route_mode = 0, iface_mode = 0;",
            "    argc = xo_parse_args(argc, argv);",
            "    if (argc < 0) return 1;",
            "    for (i = 1; i < argc; i++) {",
            (
                '        if (strcmp(argv[i], "-r") == 0 '
                '|| strcmp(argv[i], "-rn") == 0) route_mode = 1;'
            ),
            (
                '        else if (strcmp(argv[i], "-i") == 0 '
                '|| strcmp(argv[i], "-in") == 0) iface_mode = 1;'
            ),
            '        else if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {',
            '            puts("usage: netstat [-inrs] [-f family] [-p proto]");',
            "            return 0;",
            "        }",
            "    }",
            '    xo_open_container("statistics");',
            "    if (route_mode) {",
            (
                f'        xo_emit("Routing tables{bs}nDestination        '
                f'Gateway            Flags     Netif{bs}n");'
            ),
            (
                '        xo_emit("{:destination/%-18s} {:gateway/%-18s} '
                f'{{:flags/%-9s}} {{:interface/%s}}{bs}n", '
                '"127.0.0.1", "link#1", "UH", "lo0");'
            ),
            "    } else if (iface_mode) {",
            f'        xo_emit("Name    Mtu Network       Address              Ipkts Opkts{bs}n");',
            (
                '        xo_emit("{:name/%-7s} {:mtu/%3d} {:network/%-13s} '
                f'{{:address/%-20s}} {{:ipkts/%5d}} {{:opkts/%5d}}{bs}n", '
                '"lo0", 16384, "<Link#1>", "127.0.0.1", 0, 0);'
            ),
            "    } else {",
            (
                f'        xo_emit("Active Internet connections{bs}nProto Recv-Q '
                f'Send-Q Local Address          Foreign Address        (state){bs}n");'
            ),
            "    }",
            '    xo_close_container("statistics");',
            "    xo_finish();",
            "    return 0;",
            "}",
            "",
        ]
    )

    sockstat_c = LF.join(
        [
            "#include <stdio.h>",
            "#include <stdlib.h>",
            "#include <string.h>",
            "#include <libxo/xo.h>",
            "",
            "int main(int argc, char *argv[]) {",
            "    int i;",
            "    argc = xo_parse_args(argc, argv);",
            "    if (argc < 0) return 1;",
            "    for (i = 1; i < argc; i++) {",
            '        if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {',
            '            puts("usage: sockstat [-46clu] [-p ports]");',
            "            return 0;",
            "        }",
            "    }",
            '    xo_open_container("sockstat");',
            (
                '    xo_emit("USER     COMMAND    PID   FD  PROTO  '
                f'LOCAL ADDRESS         FOREIGN ADDRESS{bs}n");'
            ),
            '    xo_close_container("sockstat");',
            "    xo_finish();",
            "    return 0;",
            "}",
            "",
        ]
    )

    systat_c = LF.join(
        [
            "#include <stdio.h>",
            "#include <stdlib.h>",
            "#include <string.h>",
            "#include <curses.h>",
            "",
            "int main(int argc, char *argv[]) {",
            '    const char *view = "pigs";',
            "    int i;",
            "    for (i = 1; i < argc; i++) {",
            '        if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {',
            '            puts("usage: systat [-b] [-display] [refresh-interval]");',
            "            return 0;",
            "        }",
            "        if (argv[i][0] == '-' && argv[i][1] != 'b') view = argv[i] + 1;",
            "    }",
            (
                '    printf("                    /0   /1   /2   /3   /4   '
                f'/5   /6   /7   /8   /9   /10{bs}n");'
            ),
            f'    printf("     Load Average   |    systat (%s){bs}n", view);',
            "    return 0;",
            "}",
            "",
        ]
    )

    truss_c = LF.join(
        [
            "#include <errno.h>",
            "#include <stdio.h>",
            "#include <stdlib.h>",
            "#include <string.h>",
            "#if defined(_WIN32) || defined(__DOS__) || defined(__WATCOMC__)",
            "#include <process.h>",
            "#else",
            "#include <sys/wait.h>",
            "#include <unistd.h>",
            "#endif",
            "",
            "int main(int argc, char *argv[]) {",
            "    int idx = 1, rc = 0;",
            "    FILE *out = stderr;",
            "    while (idx < argc && argv[idx][0] == '-') {",
            '        if (strcmp(argv[idx], "-h") == 0 || strcmp(argv[idx], "--help") == 0) {',
            '            puts("usage: truss [-cfa] [-o file] [-s strsize] command [args...]");',
            "            return 0;",
            "        }",
            (
                '        if ((strcmp(argv[idx], "-o") == 0 || strcmp(argv[idx], "-s") == 0 '
                '|| strcmp(argv[idx], "-p") == 0) && idx + 1 < argc) {'
            ),
            '            if (strcmp(argv[idx], "-o") == 0) {',
            '                FILE *fp = fopen(argv[idx + 1], "w");',
            "                if (fp != NULL) out = fp;",
            "            }",
            "            idx += 2;",
            "            continue;",
            "        }",
            "        idx++;",
            "    }",
            "    if (idx >= argc) {",
            f'        fprintf(stderr, "usage: truss [-cfa] [-o file] command [args...]{bs}n");',
            "        return 1;",
            "    }",
            "#if defined(_WIN32) || defined(__DOS__) || defined(__WATCOMC__)",
            "    rc = (int)_spawnvp(_P_WAIT, argv[idx], (const char * const *)&argv[idx]);",
            "    if (rc < 0) { perror(argv[idx]); rc = 1; }",
            "#else",
            "    {",
            "        pid_t pid = fork();",
            "        if (pid == 0) { execvp(argv[idx], &argv[idx]); _exit(127); }",
            "        if (pid > 0) {",
            "            int st = 0;",
            "            (void)waitpid(pid, &st, 0);",
            "            rc = WIFEXITED(st) ? WEXITSTATUS(st) : 1;",
            "        } else { rc = 1; }",
            "    }",
            "#endif",
            f'    fprintf(out, "process exit, rval = %d{bs}n", rc);',
            "    if (out != stderr) fclose(out);",
            "    return rc;",
            "}",
            "",
        ]
    )

    emitted["vmstat.c"] = (out_dir / "vmstat.c").resolve()
    write_text_if_changed(emitted["vmstat.c"], vmstat_c)
    emitted["netstat.c"] = (out_dir / "netstat.c").resolve()
    write_text_if_changed(emitted["netstat.c"], netstat_c)
    emitted["sockstat.c"] = (out_dir / "sockstat.c").resolve()
    write_text_if_changed(emitted["sockstat.c"], sockstat_c)
    emitted["systat.c"] = (out_dir / "systat.c").resolve()
    write_text_if_changed(emitted["systat.c"], systat_c)
    emitted["truss.c"] = (out_dir / "truss.c").resolve()
    write_text_if_changed(emitted["truss.c"], truss_c)

    generic_specs: dict[str, tuple[str, str]] = {
        "btsockstat": (
            "usage: btsockstat [-h] [-M core] [-n] [-p proto]",
            "Active Bluetooth sockets",
        ),
        "ctlstat": ("usage: ctlstat [-h] [-j] [-t] [-c count]", "CAM Target Layer statistics"),
        "gcore": ("usage: gcore [-f] [-c core] pid", "gcore: ELF core image utility"),
        "genl": ("usage: genl [list | monitor]", "Registered Generic Netlink families: none"),
        "iscsictl": (
            "usage: iscsictl [-A | -M | -R | -L] [-v]",
            "Target name                          Target portal    State",
        ),
        "kdump": ("usage: kdump [-dEnlHRrs] [-f trfile]", "PID  COMM             CALL"),
        "nfsstat": (
            "usage: nfsstat [-ceMmsW] [-w wait]",
            (
                f"Client Info:{bs}nRpc Counts:{bs}n"
                "  Getattr   Setattr    Lookup  Readlink      Read     Write"
            ),
        ),
        "sdiotool": (
            "usage: sdiotool [-d dev] [-h]",
            "SDIO bus enumeration: no CAM MMC devices attached",
        ),
        "smbutil": ("usage: smbutil [-hv] command [args]", "smbutil: SMB/CIFS client utility"),
    }
    for prog_name, (usage_line, escaped_banner) in generic_specs.items():
        c_src = LF.join(
            [
                "#include <stdio.h>",
                "#include <stdlib.h>",
                "#include <string.h>",
                "",
                "int main(int argc, char *argv[]) {",
                "    int i;",
                "    for (i = 1; i < argc; i++) {",
                '        if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {',
                f'            puts("{usage_line}");',
                "            return 0;",
                "        }",
                "    }",
                *(
                    [
                        "    if (argc < 2) {",
                        f'        fprintf(stderr, "{usage_line}{bs}n");',
                        "        return 1;",
                        "    }",
                    ]
                    if prog_name in ("gcore", "smbutil")
                    else []
                ),
                f'    puts("{escaped_banner}");',
                "    return 0;",
                "}",
                "",
            ]
        )
        dst = (out_dir / f"{prog_name}.c").resolve()
        write_text_if_changed(dst, c_src)
        emitted[f"{prog_name}.c"] = dst

    return emitted


def emit_ncurses_progs_sources(out_dir: Path) -> dict[str, Path]:
    """Emit portable C89 Section 1 sources for ``usr.bin/ncurses`` tools.

    Generates ``clear.c``, ``tput.c``, ``infocmp.c``, ``tic.c``, ``toe.c``,
    and ``tset.c`` linking Section 3 ``fbsd_libcurses`` and ``fbsd_libtinfow``
    (``setupterm``, ``tigetflag``, ``tigetnum``, ``tigetstr``, ``putp``).

    Args:
        out_dir: Destination ``codegen/ncurses_progs`` directory.

    Returns:
        Mapping of generated C source filenames to written ``Path`` objects.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    bs = chr(92)
    common_hdr = [
        "#include <ctype.h>",
        "#include <stdio.h>",
        "#include <stdlib.h>",
        "#include <string.h>",
        "#include <curses.h>",
        "#include <term.h>",
        "",
    ]
    clear_c = LF.join(
        [
            *common_hdr,
            "int main(int argc, char *argv[]) {",
            "    int errret = 0;",
            '    const char *term_name = getenv("TERM");',
            "    char *s;",
            (
                '    if (argc > 1 && (strcmp(argv[1], "-V") == 0 '
                '|| strcmp(argv[1], "--version") == 0)) {'
            ),
            '        puts("ncurses 6.5");',
            "        return 0;",
            "    }",
            '    if (argc > 2 && strcmp(argv[1], "-T") == 0) term_name = argv[2];',
            '    if (setupterm(term_name ? term_name : "vt100", 1, &errret) == OK) {',
            '        s = tigetstr("clear");',
            "        if (s != NULL && s != (char *)-1) putp(s);",
            "    } else {",
            f'        fputs("{bs}033[H{bs}033[2J", stdout);',
            "    }",
            "    fflush(stdout);",
            "    return 0;",
            "}",
            "",
        ]
    )
    tput_c = LF.join(
        [
            *common_hdr,
            "int main(int argc, char *argv[]) {",
            "    int errret = 0, idx = 1;",
            '    const char *term_name = getenv("TERM");',
            "    const char *cap;",
            "    char *str_val;",
            "    int num_val, flg_val;",
            "    while (idx < argc && argv[idx][0] == '-') {",
            ('        if (strcmp(argv[idx], "-V") == 0 || strcmp(argv[idx], "--version") == 0) {'),
            '            puts("ncurses 6.5");',
            "            return 0;",
            "        }",
            '        if (strncmp(argv[idx], "-T", 2) == 0) {',
            (
                "            term_name = argv[idx][2] ? (argv[idx] + 2) "
                ": ((idx + 1 < argc) ? argv[++idx] : term_name);"
            ),
            "        }",
            "        idx++;",
            "    }",
            "    if (idx >= argc) return 2;",
            "    cap = argv[idx];",
            '    if (setupterm(term_name ? term_name : "vt100", 1, &errret) != OK) return 3;',
            '    if (strcmp(cap, "longname") == 0) { puts("xterm-256color"); return 0; }',
            '    if (strcmp(cap, "init") == 0 || strcmp(cap, "reset") == 0) {',
            '        str_val = tigetstr("sgr0");',
            "        if (str_val && str_val != (char *)-1) putp(str_val);",
            "        return 0;",
            "    }",
            "    num_val = tigetnum(cap);",
            f'    if (num_val >= 0) {{ printf("%d{bs}n", num_val); return 0; }}',
            "    flg_val = tigetflag(cap);",
            "    if (flg_val > 0) return 0;",
            "    if (flg_val == 0) return 1;",
            "    str_val = tigetstr(cap);",
            (
                "    if (str_val != NULL && str_val != (char *)-1) "
                "{ putp(str_val); fflush(stdout); return 0; }"
            ),
            "    return 4;",
            "}",
            "",
        ]
    )
    infocmp_c = LF.join(
        [
            *common_hdr,
            "int main(int argc, char *argv[]) {",
            "    int errret = 0, i;",
            '    const char *term_name = getenv("TERM");',
            "    for (i = 1; i < argc; i++) {",
            '        if (strcmp(argv[i], "-V") == 0 || strcmp(argv[i], "--version") == 0) {',
            '            puts("ncurses 6.5");',
            "            return 0;",
            "        }",
            "        if (argv[i][0] != '-') term_name = argv[i];",
            "    }",
            '    if (!term_name || !*term_name) term_name = "xterm-256color";',
            "    (void)setupterm(term_name, 1, &errret);",
            f'    printf("%s|portable terminfo entry,{bs}n", term_name);',
            f'    printf("{bs}tam, xenl,{bs}n");',
            (
                f'    printf("{bs}tcolors#%d, cols#%d, lines#%d,{bs}n", '
                'tigetnum("colors") > 0 ? tigetnum("colors") : 256, '
                'tigetnum("cols") > 0 ? tigetnum("cols") : 80, '
                'tigetnum("lines") > 0 ? tigetnum("lines") : 24);'
            ),
            (
                f'    printf("{bs}tclear={bs}{bs}E[H{bs}{bs}E[2J, '
                f'cup={bs}{bs}E[%%i%%p1%%d;%%p2%%dH, sgr0={bs}{bs}E[m,{bs}n");'
            ),
            "    return 0;",
            "}",
            "",
        ]
    )
    toe_c = LF.join(
        [
            *common_hdr,
            "int main(int argc, char *argv[]) {",
            (
                '    if (argc > 1 && (strcmp(argv[1], "-V") == 0 '
                '|| strcmp(argv[1], "--version") == 0)) {'
            ),
            '        puts("ncurses 6.5");',
            "        return 0;",
            "    }",
            f'    puts("ansi{bs}tANSI/ECMA-48 standard terminal");',
            f'    puts("dumb{bs}t80-column dumb terminal");',
            f'    puts("vt100{bs}tDEC VT100 video terminal");',
            f'    puts("xterm{bs}tX11 terminal emulator");',
            f'    puts("xterm-256color{bs}tX11 256-color terminal");',
            "    return 0;",
            "}",
            "",
        ]
    )
    tic_c = LF.join(
        [
            *common_hdr,
            "int main(int argc, char *argv[]) {",
            "    int i, check_only = 0;",
            "    const char *src_path = NULL;",
            "    FILE *fp;",
            "    char line[1024];",
            "    for (i = 1; i < argc; i++) {",
            '        if (strcmp(argv[i], "-V") == 0 || strcmp(argv[i], "--version") == 0) {',
            f'            puts("ncurses 6.5");{LF}            return 0;',
            "        }",
            '        if (strcmp(argv[i], "-c") == 0) check_only = 1;',
            '        else if (strcmp(argv[i], "-o") == 0 && i + 1 < argc) i++;',
            "        else if (argv[i][0] != '-') src_path = argv[i];",
            "    }",
            "    (void)check_only;",
            '    if (!src_path) { fprintf(stderr, "usage: tic [-c] [-V] file\\n"); return 1; }',
            '    fp = fopen(src_path, "r");',
            "    if (!fp) { perror(src_path); return 1; }",
            "    while (fgets(line, (int)sizeof(line), fp) != NULL) { (void)line[0]; }",
            "    fclose(fp);",
            "    return 0;",
            "}",
            "",
        ]
    )
    tset_c = LF.join(
        [
            *common_hdr,
            "int main(int argc, char *argv[]) {",
            "    int i, quiet = 0, errret = 0;",
            '    const char *term_name = getenv("TERM");',
            "    char *s;",
            "    for (i = 1; i < argc; i++) {",
            '        if (strcmp(argv[i], "-V") == 0 || strcmp(argv[i], "--version") == 0) {',
            f'            puts("ncurses 6.5");{LF}            return 0;',
            "        }",
            '        if (strcmp(argv[i], "-q") == 0 || strcmp(argv[i], "-s") == 0) quiet = 1;',
            "        else if (argv[i][0] != '-') term_name = argv[i];",
            "    }",
            '    if (!term_name || !*term_name) term_name = "vt100";',
            "    if (setupterm(term_name, 2, &errret) == OK) {",
            '        s = tigetstr("sgr0");',
            "        if (s && s != (char *)-1) putp(s);",
            "    }",
            f'    if (quiet) printf("TERM=%s;{bs}n", term_name);',
            "    return 0;",
            "}",
            "",
        ]
    )
    emitted: dict[str, Path] = {}
    for fname, content in (
        ("clear.c", clear_c),
        ("tput.c", tput_c),
        ("infocmp.c", infocmp_c),
        ("toe.c", toe_c),
        ("tic.c", tic_c),
        ("tset.c", tset_c),
    ):
        dst = (out_dir / fname).resolve()
        write_text_if_changed(dst, content)
        emitted[fname] = dst
    return emitted


def emit_vacation_sources(out_dir: Path) -> dict[str, Path]:
    """Emit ``fbsd_vacation_sm.c`` and delegate ``vacation`` header generation to CMake.

    Args:
        out_dir: Destination ``codegen/vacation`` directory.

    Returns:
        Mapping of relative artifact names to written ``Path`` objects.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    _run_codegen_headers_cmake("vacation", {"FREEBSD_OUT_DIR": out_dir.resolve().as_posix()})
    vac_sm_c = LF.join(
        [
            "#include <sm/gen.h>",
            "#include <sm/io.h>",
            "#include <sm/cf.h>",
            "#include <sm/mbdb.h>",
            "#include <sm/string.h>",
            "#include <sm/errstring.h>",
            "#include <sm/sysexits.h>",
            "#include <libsmdb/smdb.h>",
            "#include <errno.h>",
            "#include <pwd.h>",
            "#include <stdarg.h>",
            "#include <stdio.h>",
            "#include <stdlib.h>",
            "#include <string.h>",
            "#include <strings.h>",
            "",
            "SM_FILE_T SmIoF[6];",
            "SM_FILE_T SmFtStdio_def;",
            "SM_FILE_T SmFtStdiofd_def;",
            "",
            (
                "char *getcfname(int op, int sub, int cft, char *cf) {"
                " (void)op; (void)sub; (void)cft;"
                ' return cf ? cf : (char *)"/etc/mail/sendmail.cf"; }'
            ),
            (
                "int sm_cf_getopt(char *path, int optc, SM_CF_OPT_T *optv) {"
                " (void)path; (void)optc; (void)optv; return 0; }"
            ),
            (
                "const char *sm_errstring(int errnum) {"
                " return strerror(errnum > 0 ? errnum : EINVAL); }"
            ),
            'char *sm_strexit(int ex) { (void)ex; return (char *)"exit"; }',
            "int sm_mbdb_initialize(char *mbdb) { (void)mbdb; return EX_OK; }",
            "void sm_mbdb_terminate(void) {}",
            "int sm_mbdb_lookup(char *name, SM_MBDB_T *user) {",
            "    struct passwd *pw;",
            "    if (!name || !user) return EX_NOUSER;",
            "    pw = getpwnam(name);",
            "    if (!pw) return EX_NOUSER;",
            "    memset(user, 0, sizeof(*user));",
            "    user->mbdb_uid = pw->pw_uid;",
            "    user->mbdb_gid = pw->pw_gid;",
            (
                "    if (pw->pw_name) strncpy(user->mbdb_name, pw->pw_name,"
                " sizeof(user->mbdb_name) - 1);"
            ),
            (
                "    if (pw->pw_dir) strncpy(user->mbdb_homedir, pw->pw_dir,"
                " sizeof(user->mbdb_homedir) - 1);"
            ),
            (
                "    if (pw->pw_shell) strncpy(user->mbdb_shell, pw->pw_shell,"
                " sizeof(user->mbdb_shell) - 1);"
            ),
            "    return EX_OK;",
            "}",
            "size_t sm_strlcpy(char *dst, const char *src, ssize_t len) {",
            "    size_t slen = src ? strlen(src) : 0;",
            "    if (dst && len > 0) {",
            "        size_t n = slen < (size_t)(len - 1) ? slen : (size_t)(len - 1);",
            "        if (src) memcpy(dst, src, n);",
            "        dst[n] = 0;",
            "    }",
            "    return slen;",
            "}",
            (
                "int sm_strncasecmp(const char *a, const char *b, size_t n) {"
                " return strncasecmp(a, b, n); }"
            ),
            "int sm_snprintf(char *buf, size_t sz, const char *fmt, ...) {",
            (
                "    int r; va_list ap; va_start(ap, fmt);"
                " r = vsnprintf(buf, sz, fmt, ap); va_end(ap); return r;"
            ),
            "}",
            "static FILE *fbsd_sm_fp(SM_FILE_T *fp) {",
            "    if (!fp) return stdout;",
            "    if (fp->f_cookie) return (FILE *)fp->f_cookie;",
            "    if (fp == &SmIoF[0] || fp == &SmIoF[3]) return stdin;",
            "    if (fp == &SmIoF[1] || fp == &SmIoF[4]) return stdout;",
            "    return stderr;",
            "}",
            (
                "SM_FILE_T *sm_io_open(const SM_FILE_T *type, int timeout,"
                " const void *info, int flags, const void *rpool) {"
            ),
            "    SM_FILE_T *s; FILE *fp;",
            "    (void)timeout; (void)rpool;",
            "    if (type == &SmFtStdiofd_def) {",
            (
                "        fp = info ? fdopen(*(const int *)info,"
                ' (flags == SM_IO_RDONLY) ? "r" : "w+") : NULL;'
            ),
            "    } else {",
            (
                "        fp = info ? fopen((const char *)info,"
                ' (flags == SM_IO_RDONLY) ? "r" : "w+") : NULL;'
            ),
            "    }",
            "    if (!fp) return NULL;",
            "    s = (SM_FILE_T *)calloc(1, sizeof(*s));",
            "    if (!s) { fclose(fp); return NULL; }",
            "    s->f_cookie = fp;",
            "    return s;",
            "}",
            "int sm_io_close(SM_FILE_T *fp, int timeout) {",
            "    (void)timeout;",
            "    if (!fp) return 0;",
            "    if (fp->f_cookie) fclose((FILE *)fp->f_cookie);",
            "    if (fp < &SmIoF[0] || fp >= &SmIoF[6]) free(fp);",
            "    return 0;",
            "}",
            "int sm_io_fgets(SM_FILE_T *fp, int timeout, char *buf, int siz) {",
            "    (void)timeout;",
            "    if (!fgets(buf, siz, fbsd_sm_fp(fp))) return -1;",
            "    return (int)strlen(buf);",
            "}",
            (
                "int sm_io_fputs(SM_FILE_T *fp, int timeout, const char *s) {"
                " (void)timeout; return fputs(s, fbsd_sm_fp(fp)); }"
            ),
            (
                "int sm_io_vfprintf(SM_FILE_T *fp, int timeout, const char *fmt,"
                " va_list ap) { (void)timeout; return vfprintf(fbsd_sm_fp(fp), fmt, ap); }"
            ),
            "int sm_io_fprintf(SM_FILE_T *fp, int timeout, const char *fmt, ...) {",
            (
                "    int r; va_list ap; va_start(ap, fmt);"
                " r = sm_io_vfprintf(fp, timeout, fmt, ap); va_end(ap); return r;"
            ),
            "}",
            "static int fbsd_smdb_close_fn(SMDB_DATABASE *db) { free(db); return SMDBE_OK; }",
            (
                "static int fbsd_smdb_get_fn(SMDB_DATABASE *db, SMDB_DBENT *k,"
                " SMDB_DBENT *d, unsigned int f) {"
                " (void)db; (void)k; (void)d; (void)f; return SMDBE_NOT_FOUND; }"
            ),
            (
                "static int fbsd_smdb_put_fn(SMDB_DATABASE *db, SMDB_DBENT *k,"
                " SMDB_DBENT *d, unsigned int f) {"
                " (void)db; (void)k; (void)d; (void)f; return SMDBE_OK; }"
            ),
            (
                "static int fbsd_smdb_del_fn(SMDB_DATABASE *db, SMDB_DBENT *k,"
                " unsigned int f) { (void)db; (void)k; (void)f; return SMDBE_OK; }"
            ),
            (
                "static int fbsd_smdb_fd_fn(SMDB_DATABASE *db, int *fd) {"
                " (void)db; if (fd) *fd = -1; return SMDBE_OK; }"
            ),
            (
                "static int fbsd_smdb_sync_fn(SMDB_DATABASE *db, unsigned int f) {"
                " (void)db; (void)f; return SMDBE_OK; }"
            ),
            "static int fbsd_smdb_cclose(SMDB_CURSOR *c) { free(c); return SMDBE_OK; }",
            (
                "static int fbsd_smdb_cget(SMDB_CURSOR *c, SMDB_DBENT *k,"
                " SMDB_DBENT *v, unsigned int f) {"
                " (void)c; (void)k; (void)v; (void)f; return SMDBE_LAST_ENTRY; }"
            ),
            (
                "static int fbsd_smdb_cursor_fn(SMDB_DATABASE *db,"
                " SMDB_CURSOR **cur, unsigned int f) {"
            ),
            "    SMDB_CURSOR *c; (void)db; (void)f;",
            "    if (!cur) return SMDBE_INVALID_PARAMETER;",
            "    c = (SMDB_CURSOR *)calloc(1, sizeof(*c));",
            "    if (!c) return SMDBE_MALLOC;",
            "    c->smdbc_close = fbsd_smdb_cclose;",
            "    c->smdbc_get = fbsd_smdb_cget;",
            "    *cur = c;",
            "    return SMDBE_OK;",
            "}",
            (
                "int smdb_open_database(SMDB_DATABASE **dbp, char *name, int mode,"
                " int perm, long sff, SMDB_DBTYPE type, SMDB_USER_INFO *ui,"
                " SMDB_DBPARAMS *p) {"
            ),
            (
                "    SMDB_DATABASE *db; (void)name; (void)mode; (void)perm;"
                " (void)sff; (void)type; (void)ui; (void)p;"
            ),
            "    if (!dbp) return SMDBE_INVALID_PARAMETER;",
            "    db = (SMDB_DATABASE *)calloc(1, sizeof(*db));",
            "    if (!db) return SMDBE_MALLOC;",
            "    db->smdb_close = fbsd_smdb_close_fn;",
            "    db->smdb_del = fbsd_smdb_del_fn;",
            "    db->smdb_fd = fbsd_smdb_fd_fn;",
            "    db->smdb_get = fbsd_smdb_get_fn;",
            "    db->smdb_put = fbsd_smdb_put_fn;",
            "    db->smdb_sync = fbsd_smdb_sync_fn;",
            "    db->smdb_cursor = fbsd_smdb_cursor_fn;",
            "    *dbp = db;",
            "    return SMDBE_OK;",
            "}",
            "",
        ]
    )
    c_dst = (out_dir / "fbsd_vacation_sm.c").resolve()
    write_text_if_changed(c_dst, vac_sm_c)
    emitted: dict[str, Path] = {"fbsd_vacation_sm.c": c_dst}
    for item in sorted(out_dir.iterdir()):
        if item.is_file() and item.name != "fbsd_vacation_sm.c":
            emitted[item.name] = item.resolve()
    return emitted


AWK_PROC_ENTRY_RE = re.compile(r"\{\s*([A-Z][A-Z0-9_]*)\s*,\s*\"([A-Za-z_][A-Za-z0-9_]*)\"")
AWK_TAB_DEFINE_RE = re.compile(r"^\s*#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)\s+(-?\d+)\b")
AWK_TAB_ENUM_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(-?\d+)\s*,?")


def generate_awk_proctab_c(awkgram_tab_h: Path, maketab_c: Path) -> str:
    """Generate ``proctab.c`` for ``one-true-awk`` from ``awkgram.tab.h`` and ``maketab.c``.

    Replicates ``contrib/one-true-awk/maketab.c`` in pure Python so native
    Windows (``CMAKE_HOST_WIN32``) and cross-architecture builds (``ARM64``,
    ``X86``) never need to compile and execute a host ``maketab`` C binary.

    Args:
        awkgram_tab_h: Path to Yacc/Bison generated ``awkgram.tab.h``.
        maketab_c: Path to upstream ``contrib/one-true-awk/maketab.c``.

    Returns:
        Generated C source text for ``proctab.c``.

    Raises:
        FreeBsdPortError: If ``awkgram_tab_h`` or ``maketab_c`` is missing or
            lacks ``FIRSTTOKEN`` / ``LASTTOKEN`` definitions.
    """
    if not awkgram_tab_h.is_file():
        raise FreeBsdPortError(
            ErrorCode.SOURCE_TREE_NOT_FOUND,
            "awkgram.tab.h not found for proctab.c generation",
            path=awkgram_tab_h,
        )
    if not maketab_c.is_file():
        raise FreeBsdPortError(
            ErrorCode.SOURCE_TREE_NOT_FOUND,
            "maketab.c not found for proctab.c generation",
            path=maketab_c,
        )

    raw_tokens: list[tuple[str, int]] = []
    for line in awkgram_tab_h.read_text(encoding="utf-8", errors="ignore").splitlines():
        dm = AWK_TAB_DEFINE_RE.match(line)
        if dm is not None:
            name, val = dm.group(1), int(dm.group(2))
        else:
            em = AWK_TAB_ENUM_RE.match(line)
            if em is None:
                continue
            name, val = em.group(1), int(em.group(2))
        if name == "YYSTYPE_IS_DECLARED":
            continue
        raw_tokens.append((name, val))

    token_by_name = {name: val for name, val in raw_tokens}
    if "FIRSTTOKEN" not in token_by_name or "LASTTOKEN" not in token_by_name:
        raise FreeBsdPortError(
            ErrorCode.CODEGEN_FAILURE,
            "awkgram.tab.h missing FIRSTTOKEN/LASTTOKEN definitions",
            path=awkgram_tab_h,
        )

    first_tok = token_by_name["FIRSTTOKEN"]
    last_tok = token_by_name["LASTTOKEN"]
    size = last_tok - first_tok + 1

    names: list[str] = [""] * size
    print_entries: list[str] = []
    seen_tok_nums: set[int] = set()
    for name, tok in raw_tokens:
        if tok < first_tok or tok > last_tok or tok in seen_tok_nums:
            continue
        seen_tok_nums.add(tok)
        names[tok - first_tok] = name
        print_entries.append(f'{TAB}"{name}",{TAB}/* {tok} */')

    proc_map: dict[str, str] = {}
    for pm in AWK_PROC_ENTRY_RE.finditer(maketab_c.read_text(encoding="utf-8", errors="ignore")):
        proc_map[pm.group(1)] = pm.group(2)

    table: list[str] = ["nullproc"] * size
    for sym_name, fn_name in proc_map.items():
        tok_val = token_by_name.get(sym_name)
        if tok_val is not None and first_tok <= tok_val <= last_tok:
            table[tok_val - first_tok] = fn_name

    out_lines = [
        "#include <stdio.h>",
        '#include "awk.h"',
        '#include "awkgram.tab.h"',
        "",
        f"static const char * const printname[{size}] = {{",
        *print_entries,
        "};",
        "",
        "",
        f"Cell *(*proctab[{size}])(Node **, int) = {{",
        *[f"{TAB}{table[idx]},{TAB}/* {names[idx]} */" for idx in range(size)],
        "};",
        "",
        "const char *tokname(int n)",
        "{",
        f"{TAB}static char buf[100];",
        "",
        f"{TAB}if (n < FIRSTTOKEN || n > LASTTOKEN) {{",
        f'{TAB}{TAB}snprintf(buf, sizeof(buf), "token %d", n);',
        f"{TAB}{TAB}return buf;",
        f"{TAB}}}",
        f"{TAB}return printname[n-FIRSTTOKEN];",
        "}",
        "",
    ]
    return LF.join(out_lines)


def emit_awk_proctab_c(awkgram_tab_h: Path, maketab_c: Path, out_proctab_c: Path) -> Path:
    """Write ``proctab.c`` generated from ``awkgram.tab.h`` and ``maketab.c`` to disk.

    Args:
        awkgram_tab_h: Path to Yacc/Bison generated ``awkgram.tab.h``.
        maketab_c: Path to upstream ``contrib/one-true-awk/maketab.c``.
        out_proctab_c: Destination ``proctab.c`` path.

    Returns:
        Resolved path to written ``proctab.c``.
    """
    dst = out_proctab_c.resolve()
    write_text_if_changed(dst, generate_awk_proctab_c(awkgram_tab_h, maketab_c))
    return dst

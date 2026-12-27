"""Out-of-tree per-binary ``CMakeLists.txt`` and subproject index generator.

Emits ``${CMAKE_BINARY_DIR}/freebsd_generated/per_binary/<prog>/CMakeLists.txt``
for every concrete FreeBSD ``usr.bin`` ``BinarySpec`` plus the orchestrator
manifest ``${CMAKE_BINARY_DIR}/freebsd_generated/per_binary_subdirs.cmake``.

Each generated ``CMakeLists.txt`` supports dual execution modes:
  1. **Standalone Top-Level Mode** (``cmake -S .../per_binary/<prog> -B build``):
     Self-contained CMake project locating ``freebsd-src`` and ``auto-win-msvc``,
     building only ``<prog>``'s transitive Section 3 libraries, compiling
     ``<prog>``, registering ``CTest`` smoke checks, and configuring ``CPack``.
  2. **Root Subdirectory Mode** (``add_subdirectory()`` from root ``CMakeLists.txt``):
     Creates ``fbsd_bin_<id>`` with ``OUTPUT_NAME "<prog>"`` (or 8.3 stem on DOS),
     stages runtime Section 3 ``.dll``s on Windows, creates ``LINKS`` alias
     binaries, and registers ``COMPONENT <prog>`` and ``COMPONENT suite`` install
     rules.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from scripts.errors import ErrorCode, FreeBsdPortError, write_text_if_changed
from scripts.multicall_prefixer import sanitize_applet_id
from scripts.parse_freebsd_usr_bin import BinarySpec

LF: str = chr(10)
BS: str = chr(92)
DQUOTE: str = chr(34)

AUTO_WIN_MSVC_CERTIFIED_TAG: str = "master"


def _posix(path: Path | str) -> str:
    """Convert ``path`` to a forward-slash CMake-safe string.

    Args:
        path: Input ``Path`` or path string.

    Returns:
        POSIX-formatted path string.
    """
    return Path(path).resolve().as_posix()


def dos_8_3_stem(name: str) -> str:
    """Derive a deterministic MS-DOS 8.3-compliant lowercase executable stem.

    Args:
        name: Upstream FreeBSD program or alias name.

    Returns:
        Alphanumeric/underscore stem of at most 8 characters.
    """
    cleaned = "".join(
        "x" if ch == "+" else ch
        for ch in name.lower()
        if ch == "+" or (ch.isascii() and (ch.isalnum() or ch == "_"))
    )[:8]
    return cleaned if cleaned else "fbsdprog"


def render_per_binary_cmakelists(
    spec: BinarySpec,
    repo_root: Path,
    freebsd_src: Path,
    generated_dir: Path,
) -> str:
    """Render the dual-mode ``CMakeLists.txt`` content for ``spec``.

    Args:
        spec: Parsed ``BinarySpec`` describing the target binary.
        repo_root: Root directory of ``freebsd-usr-bin-windows``.
        freebsd_src: Root directory of ``../freebsd-src``.
        generated_dir: Out-of-tree ``freebsd_generated`` directory.

    Returns:
        Complete ``CMakeLists.txt`` text for ``spec.prog``.

    Raises:
        FreeBsdPortError: If ``spec`` has no compilable C/C++/Yacc/Lex sources.
    """
    if not spec.sources and not spec.yacc_sources and not spec.lex_sources:
        raise FreeBsdPortError(
            ErrorCode.CMAKE_EMIT_ERROR,
            f"Cannot emit CMakeLists.txt for binary with zero sources: {spec.prog!r}",
        )

    safe_id = sanitize_applet_id(spec.prog)
    upper_id = safe_id.upper()
    dos_stem = dos_8_3_stem(spec.prog)
    langs = "C CXX" if spec.is_cxx else "C"
    repo_posix = _posix(repo_root)
    fbsd_posix = _posix(freebsd_src)
    gen_posix = _posix(generated_dir)
    gen_inc_posix = _posix(generated_dir / "include")

    lines = [
        f"# Automatically generated per-binary CMakeLists.txt for {spec.prog} ({spec.subdir})",
        "cmake_minimum_required(VERSION 3.24)",
        "if(POLICY CMP0141)",
        "    cmake_policy(SET CMP0141 NEW)",
        "endif()",
        "",
        "if(CMAKE_SOURCE_DIR STREQUAL CMAKE_CURRENT_SOURCE_DIR)",
        "    set(_FBSD_STANDALONE_BINARY ON)",
        "    set(_fbsd_user_had_build_type OFF)",
        "    if(DEFINED CACHE{CMAKE_BUILD_TYPE})",
        "        set(_fbsd_user_had_build_type ON)",
        "    endif()",
        f"    project(freebsd_usr_bin_{safe_id} VERSION 15.0.0 LANGUAGES {langs})",
        '    if((WATCOM OR CMAKE_SYSTEM_NAME STREQUAL "DOS") AND NOT _fbsd_user_had_build_type)',
        (
            '        set(CMAKE_BUILD_TYPE "MinSizeRel" CACHE STRING '
            '"Default build type for DOS" FORCE)'
        ),
        "    endif()",
        "else()",
        "    set(_FBSD_STANDALONE_BINARY OFF)",
        "endif()",
    ]
    if spec.is_cxx:
        lines.extend(
            [
                "if(NOT FREEBSD_TARGET_DOS)",
                "    enable_language(CXX)",
                "endif()",
            ]
        )
    lines.extend(
        [
            "",
            f'set(FREEBSD_REPO_ROOT "{repo_posix}" CACHE PATH "freebsd-usr-bin-windows root")',
            f'set(FREEBSD_SRC_DIR "{fbsd_posix}" CACHE PATH "Upstream freebsd-src root")',
            f'set(FREEBSD_GEN_DIR "{gen_posix}" CACHE PATH "Generated FreeBSD artifacts dir")',
            f'set(FREEBSD_GEN_INC "{gen_inc_posix}" CACHE PATH "Generated FreeBSD include dir")',
            (
                "foreach(_fbsd_pvar IN ITEMS "
                "FREEBSD_REPO_ROOT FREEBSD_SRC_DIR FREEBSD_GEN_DIR FREEBSD_GEN_INC)"
            ),
            '    if(DEFINED ${_fbsd_pvar} AND NOT "${${_fbsd_pvar}}" STREQUAL "")',
            '        file(TO_CMAKE_PATH "${${_fbsd_pvar}}" _fbsd_pnorm)',
            '        get_filename_component(_fbsd_pabs "${_fbsd_pnorm}" ABSOLUTE)',
            '        set(${_fbsd_pvar} "${_fbsd_pabs}" CACHE PATH "" FORCE)',
            "    endif()",
            "endforeach()",
            "unset(_fbsd_pvar)",
            "unset(_fbsd_pnorm)",
            "unset(_fbsd_pabs)",
            "",
            "if(_FBSD_STANDALONE_BINARY)",
            '    option(BUILD_TESTING "Enable CTest smoke checks" ON)',
            '    option(FREEBSD_USE_AUTO_WIN_MSVC "Link auto-win-msvc polyfill library" ON)',
            '    option(FREEBSD_SECTION3_SHARED "Build Section 3 libs as SHARED" ON)',
            '    if(WATCOM OR CMAKE_SYSTEM_NAME STREQUAL "DOS")',
            "        set(FREEBSD_TARGET_DOS ON)",
            "        set(FREEBSD_SECTION3_SHARED OFF)",
            "    else()",
            "        set(FREEBSD_TARGET_DOS OFF)",
            "    endif()",
            "    if(FREEBSD_USE_AUTO_WIN_MSVC)",
            "        include(FetchContent)",
            '        set(_saved_build_testing "${BUILD_TESTING}")',
            '        set(BUILD_TESTING OFF CACHE BOOL "" FORCE)',
            '        set(AUTO_WIN_MSVC_BUILD_TESTING OFF CACHE BOOL "" FORCE)',
            '        set(AUTO_WIN_MSVC_UNICODE OFF CACHE BOOL "" FORCE)',
            (
                "        option(FREEBSD_AUTO_WIN_MSVC_PREFER_LOCAL "
                '"Use sibling ../auto-win-msvc or ./auto-win-msvc checkout when present" ON)'
            ),
            "        if(NOT FREEBSD_AUTO_WIN_MSVC_PREFER_LOCAL AND _FBSD_AUTO_DETECTED_AWM)",
            "            unset(FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC CACHE)",
            "            unset(FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC)",
            "            unset(_FBSD_AUTO_DETECTED_AWM CACHE)",
            "        endif()",
            (
                "        if(DEFINED FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC "
                'AND NOT "${FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC}" STREQUAL "")'
            ),
            (
                '            file(TO_CMAKE_PATH "${FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC}" '
                "_awm_pnorm)"
            ),
            '            get_filename_component(_awm_pabs "${_awm_pnorm}" ABSOLUTE)',
            (
                '            set(FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC "${_awm_pabs}" '
                'CACHE PATH "" FORCE)'
            ),
            "            unset(_awm_pnorm)",
            "            unset(_awm_pabs)",
            "        elseif(FREEBSD_AUTO_WIN_MSVC_PREFER_LOCAL)",
            "            foreach(_awm_cand",
            '                "${FREEBSD_REPO_ROOT}/../auto-win-msvc"',
            '                "${FREEBSD_REPO_ROOT}/auto-win-msvc"',
            "            )",
            '                if(EXISTS "${_awm_cand}/CMakeLists.txt")',
            '                    get_filename_component(_LOCAL_AWM "${_awm_cand}" ABSOLUTE)',
            '                    set(FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC "${_LOCAL_AWM}")',
            (
                "                    set(_FBSD_AUTO_DETECTED_AWM ON CACHE INTERNAL "
                '"Auto-detected local auto-win-msvc")'
            ),
            "                    break()",
            "                endif()",
            "            endforeach()",
            "        endif()",
            (
                "        set(FETCHCONTENT_UPDATES_DISCONNECTED_AUTO_WIN_MSVC "
                'OFF CACHE BOOL "Fetch certified auto_win_msvc revision" FORCE)'
            ),
            (
                '        file(REMOVE "${CMAKE_BINARY_DIR}'
                '/CMakeFiles/fc-stamp/auto_win_msvc/update.stamp")'
            ),
            "        foreach(_fbsd_git_env",
            "            GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "            GIT_COMMON_DIR",
            "            GIT_CONFIG",
            "            GIT_CONFIG_COUNT",
            "            GIT_CONFIG_PARAMETERS",
            "            GIT_DIR",
            "            GIT_GRAFT_FILE",
            "            GIT_IMPLICIT_WORK_TREE",
            "            GIT_INDEX_FILE",
            "            GIT_NAMESPACE",
            "            GIT_NO_REPLACE_OBJECTS",
            "            GIT_OBJECT_DIRECTORY",
            "            GIT_PREFIX",
            "            GIT_REPLACE_REF_BASE",
            "            GIT_SHALLOW_FILE",
            "            GIT_SUPER_PREFIX",
            "            GIT_WORK_TREE",
            "        )",
            "            unset(ENV{${_fbsd_git_env}})",
            "        endforeach()",
            "        unset(_fbsd_git_env)",
            "        FetchContent_Declare(",
            "            auto_win_msvc",
            "            GIT_REPOSITORY https://github.com/SamuelMarks/auto-win-msvc.git",
            f"            GIT_TAG {AUTO_WIN_MSVC_CERTIFIED_TAG}",
            "            GIT_REMOTE_UPDATE_STRATEGY CHECKOUT",
            "        )",
            "        FetchContent_MakeAvailable(auto_win_msvc)",
            '        set(BUILD_TESTING "${_saved_build_testing}" CACHE BOOL "" FORCE)',
            (
                "        foreach(_awm_tgt IN ITEMS "
                "auto-win-msvc linux-epoll wepoll pcre2-8-static pcre2-posix-static)"
            ),
            "            if(TARGET ${_awm_tgt})",
            "                if(NOT FREEBSD_TARGET_DOS)",
            (
                "                    set_target_properties(${_awm_tgt} PROPERTIES "
                "POSITION_INDEPENDENT_CODE ON)"
            ),
            "                endif()",
            "                target_compile_definitions(${_awm_tgt} PRIVATE",
            "                    $<$<BOOL:${MSVC}>:_CRT_SECURE_NO_WARNINGS _CRT_RAND_S>",
            "                )",
            "            endif()",
            "        endforeach()",
            '        if(EXISTS "${auto_win_msvc_SOURCE_DIR}/cmake/AutoWinMsvcTransform.cmake")',
            '            include("${auto_win_msvc_SOURCE_DIR}/cmake/AutoWinMsvcTransform.cmake")',
            "        endif()",
            "    endif()",
        ]
    )

    if spec.yacc_sources or spec.lex_sources:
        lines.extend(
            [
                '    if(EXISTS "${FREEBSD_REPO_ROOT}/cmake/FreeBsdBootstrapTools.cmake")',
                '        include("${FREEBSD_REPO_ROOT}/cmake/FreeBsdBootstrapTools.cmake")',
                "    endif()",
            ]
        )

    if spec.section3_targets:
        s3_joined = ";".join(spec.section3_targets)
        lines.extend(
            [
                f'    set(FREEBSD_REQUIRED_SECTION3_LIBS "{s3_joined}")',
                '    if(EXISTS "${FREEBSD_REPO_ROOT}/cmake/FreeBsdInternalLibs.cmake")',
                '        include("${FREEBSD_REPO_ROOT}/cmake/FreeBsdInternalLibs.cmake")',
                "    endif()",
            ]
        )

    lines.extend(["endif()", ""])

    lines.append(f"set(_FBSD_{upper_id}_RAW_SOURCES")
    for src in spec.sources:
        lines.append(f'    "{_posix(src)}"')
    lines.append(")")
    lines.extend(
        [
            'if(_FBSD_STANDALONE_BINARY AND EXISTS "${FREEBSD_GEN_DIR}/src/freebsd_libcompat.c")',
            (
                f"    list(APPEND _FBSD_{upper_id}_RAW_SOURCES "
                '"${FREEBSD_GEN_DIR}/src/freebsd_libcompat.c")'
            ),
            "endif()",
        ]
    )

    if spec.yacc_sources or spec.lex_sources:
        lines.extend(
            [
                "if(COMMAND freebsd_compile_yacc_lex)",
                "    freebsd_compile_yacc_lex(",
                f'        TARGET_ID "{safe_id}"',
                f'        OUT_DIR "${{FREEBSD_GEN_DIR}}/codegen/{safe_id}"',
            ]
        )
        if spec.yacc_sources:
            y_joined = " ".join(f'"{_posix(y)}"' for y in spec.yacc_sources)
            lines.append(f"        YACC_SOURCES {y_joined}")
        if spec.lex_sources:
            l_joined = " ".join(f'"{_posix(lx)}"' for lx in spec.lex_sources)
            lines.append(f"        LEX_SOURCES {l_joined}")
        lines.extend(
            [
                f"        OUT_SOURCES_VAR _FBSD_{upper_id}_CODEGEN_SOURCES",
                f"        OUT_HEADERS_VAR _FBSD_{upper_id}_CODEGEN_HEADERS",
                f"        OUT_INC_VAR _FBSD_{upper_id}_CODEGEN_INC",
                "    )",
                (
                    f"    list(APPEND _FBSD_{upper_id}_RAW_SOURCES "
                    f"${{_FBSD_{upper_id}_CODEGEN_SOURCES}})"
                ),
                "endif()",
            ]
        )

    inc_posix_list = [_posix(inc) for inc in spec.include_dirs]
    hdr_dep_arg = f" ${{_FBSD_{upper_id}_CODEGEN_HEADERS}}" if spec.yacc_sources else ""
    lines.extend(
        [
            "",
            f"if(COMMAND auto_win_msvc_transform_sources AND _FBSD_{upper_id}_RAW_SOURCES)",
            '    get_filename_component(_FBSD_REAL_SRC_DIR "${FREEBSD_SRC_DIR}" REALPATH)',
            '    set(_FBSD_XFORM_EXTRA_ARGS "")',
            "    if(NOT WIN32 AND NOT MSVC AND NOT FREEBSD_TARGET_DOS)",
            (
                "        set(_FBSD_XFORM_EXTRA_ARGS "
                '"--bsd-compat" "--passes=macros,gnu,c_lowering,msvc_port")'
            ),
            "    endif()",
            "    auto_win_msvc_transform_sources(",
            f'        OUTPUT_DIR "${{CMAKE_CURRENT_BINARY_DIR}}/transformed_{safe_id}"',
            f"        OUTPUT_VAR _FBSD_{upper_id}_ACTIVE_SOURCES",
            '        SOURCE_ROOT "${_FBSD_REAL_SRC_DIR}"',
            "        TRANSFORM_HEADERS",
            "        NO_GLOBAL_INCLUDE_DIRS",
            "        EXTRA_ARGS ${_FBSD_XFORM_EXTRA_ARGS}",
        ]
    )
    if inc_posix_list:
        inc_joined = " ".join(f'"{inc_p}"' for inc_p in inc_posix_list)
        lines.append(f"        INCLUDE_DIRS {inc_joined}")
    lines.extend(
        [
            f"        SOURCES ${{_FBSD_{upper_id}_RAW_SOURCES}}",
            "    )",
            "else()",
            (f"    set(_FBSD_{upper_id}_ACTIVE_SOURCES ${{_FBSD_{upper_id}_RAW_SOURCES}})"),
            "endif()",
            "",
            "if(_FBSD_STANDALONE_BINARY)",
            f'    set(_FBSD_TARGET "{spec.prog}")',
            "else()",
            f'    set(_FBSD_TARGET "fbsd_bin_{safe_id}")',
            "endif()",
            "",
            "add_executable(${_FBSD_TARGET})",
            (
                f"target_sources(${{_FBSD_TARGET}} PRIVATE "
                f"${{_FBSD_{upper_id}_ACTIVE_SOURCES}}{hdr_dep_arg})"
            ),
            'if("c_std_11" IN_LIST CMAKE_C_COMPILE_FEATURES)',
            "    target_compile_features(${_FBSD_TARGET} PRIVATE c_std_11)",
            (
                "    set_target_properties(${_FBSD_TARGET} PROPERTIES "
                "C_STANDARD 11 C_STANDARD_REQUIRED ON)"
            ),
            "endif()",
        ]
    )
    if spec.is_cxx:
        lines.extend(
            [
                'if(NOT FREEBSD_TARGET_DOS AND "cxx_std_17" IN_LIST CMAKE_CXX_COMPILE_FEATURES)',
                "    target_compile_features(${_FBSD_TARGET} PRIVATE cxx_std_17)",
                (
                    "    set_target_properties(${_FBSD_TARGET} PROPERTIES "
                    "CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON)"
                ),
                "endif()",
            ]
        )
    lines.extend(
        [
            "set_target_properties(${_FBSD_TARGET} PROPERTIES",
            f'    OUTPUT_NAME "{spec.prog}"',
            '    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"',
            ")",
        ]
    )
    if dos_stem != spec.prog:
        lines.extend(
            [
                "if(FREEBSD_TARGET_DOS)",
                f'    set_target_properties(${{_FBSD_TARGET}} PROPERTIES OUTPUT_NAME "{dos_stem}")',
                "endif()",
            ]
        )

    lines.extend(
        [
            "",
            "target_include_directories(${_FBSD_TARGET} BEFORE PRIVATE",
            f'    "${{CMAKE_CURRENT_BINARY_DIR}}/transformed_{safe_id}"',
        ]
    )
    fbsd_prefix = f"{fbsd_posix}/"
    fbsd_real_prefix = f"{_posix(freebsd_src.resolve())}/"
    for inc_p in inc_posix_list:
        for pfx in (fbsd_prefix, fbsd_real_prefix):
            if inc_p.startswith(pfx):
                rel_inc = inc_p[len(pfx) :]
                lines.append(f'    "${{CMAKE_CURRENT_BINARY_DIR}}/transformed_{safe_id}/{rel_inc}"')
                if rel_inc == "contrib/pkgconf" and "fbsd_libpkgconf" in spec.section3_targets:
                    lines.append(
                        f'    "${{CMAKE_BINARY_DIR}}/transformed_s3_fbsd_libpkgconf/{rel_inc}"'
                    )
                break
        lines.append(f'    "{inc_p}"')
    if spec.yacc_sources or spec.lex_sources:
        lines.append(f"    ${{_FBSD_{upper_id}_CODEGEN_INC}}")
    lines.extend(
        [
            f'    "{gen_inc_posix}"',
            '    "${CMAKE_BINARY_DIR}/posix_includes"',
            ")",
            "if(DEFINED auto_win_msvc_SOURCE_DIR)",
            (
                "    target_include_directories(${_FBSD_TARGET} PRIVATE "
                '"${auto_win_msvc_SOURCE_DIR}/include")'
            ),
            "endif()",
            "",
            "target_compile_definitions(${_FBSD_TARGET} PRIVATE",
            (
                "    $<$<NOT:$<BOOL:${WIN32}>>:_GNU_SOURCE=1>"
                if spec.prog == "zstd"
                else "    _GNU_SOURCE=1"
            ),
            "    WITHOUT_CAPSICUM=1",
            "    WITHOUT_CASPER=1",
        ]
    )
    dos_str_defs: list[str] = []
    bracket_defs: list[str] = []
    for cdef in spec.compile_defs:
        eq_pos = cdef.find("=")
        if eq_pos > 0:
            lhs = cdef[:eq_pos]
            rhs = cdef[eq_pos + 1 :]
            if (
                len(rhs) >= 4
                and rhs.startswith("'" + DQUOTE)
                and rhs.endswith(DQUOTE + "'")
                and all(ch.isascii() and (ch.isalnum() or ch == "_") for ch in lhs)
            ):
                cleaned = f"{lhs}={rhs[1:-1]}"
            else:
                cleaned = cdef
        else:
            cleaned = cdef
        cleaned = DQUOTE.join(cleaned.split(BS + DQUOTE))
        if DQUOTE in cleaned or BS in cleaned:
            if cleaned.find("=") > 0:
                dos_str_defs.append(cleaned)
            bracket_defs.append(f"        [=[{cleaned}]=]")
        else:
            lines.append(f'    "{cleaned}"')
    lines.extend(
        [
            (
                "    $<$<AND:$<BOOL:${UNIX}>,"
                "$<NOT:$<STREQUAL:${CMAKE_SYSTEM_NAME},FreeBSD>>>:"
                "AUTO_WIN_MSVC_BSD_PASSWD=1>"
            ),
            "    $<$<BOOL:${FREEBSD_TARGET_DOS}>:__DOS__=1>",
            "    $<$<BOOL:${MSVC}>:_CRT_SECURE_NO_WARNINGS>",
            "    $<$<BOOL:${MSVC}>:_CRT_RAND_S>",
            "    $<$<BOOL:${MSVC}>:_CRT_NONSTDC_NO_DEPRECATE>",
            "    $<$<BOOL:${MSVC}>:_CRT_NONSTDC_NO_WARNINGS>",
            "    $<$<BOOL:${MSVC}>:_CRT_STDIO_ISO_WIDE_SPECIFIERS=1>",
            "    $<$<BOOL:${WIN32}>:WIN32_LEAN_AND_MEAN>",
            "    $<$<BOOL:${WIN32}>:NOMINMAX>",
            ")",
            "",
        ]
    )
    if bracket_defs:
        lines.append("if(NOT FREEBSD_TARGET_DOS)")
        lines.append("    target_compile_definitions(${_FBSD_TARGET} PRIVATE")
        lines.extend(bracket_defs)
        lines.append("    )")
        lines.append("endif()")
    lines.extend(
        [
            'set(_AWM_CFG "${CMAKE_BINARY_DIR}/posix_includes/auto-win-msvc-configure.h")',
            'set(_PREINC "${FREEBSD_GEN_DIR}/include/freebsd_compat_preinclude.h")',
            'if(EXISTS "${_AWM_CFG}")',
            "    if(FREEBSD_TARGET_DOS)",
            '        file(TO_NATIVE_PATH "${_AWM_CFG}" _AWM_NAT)',
            '        target_compile_options(${_FBSD_TARGET} PRIVATE "-fi=${_AWM_NAT}")',
            "    elseif(MSVC)",
            '        target_compile_options(${_FBSD_TARGET} PRIVATE "/FI${_AWM_CFG}")',
            "    else()",
            '        target_compile_options(${_FBSD_TARGET} PRIVATE "SHELL:-include ${_AWM_CFG}")',
            "    endif()",
            "endif()",
        ]
    )
    if dos_str_defs:
        dos_defs_cmake = [f"            [=[{entry}]=]" for entry in dos_str_defs]
        lines.extend(
            [
                "if(FREEBSD_TARGET_DOS)",
                '    include("${FREEBSD_REPO_ROOT}/cmake/FreeBsdCodegenHeaders.cmake")',
                f'    set(_DOS_STRDEFS "${{CMAKE_CURRENT_BINARY_DIR}}/fbsd_strdefs_{safe_id}.h")',
                "    freebsd_emit_dos_strdefs_header(",
                '        OUTPUT "${_DOS_STRDEFS}"',
                '        PREINCLUDE "${_PREINC}"',
                "        DEFS",
                *dos_defs_cmake,
                "    )",
                '    file(TO_NATIVE_PATH "${_DOS_STRDEFS}" _DOS_STRDEFS_NAT)',
                '    target_compile_options(${_FBSD_TARGET} PRIVATE "-fi=${_DOS_STRDEFS_NAT}")',
                'elseif(EXISTS "${_PREINC}")',
                "    if(MSVC)",
                '        target_compile_options(${_FBSD_TARGET} PRIVATE "/FI${_PREINC}")',
                "    else()",
                (
                    "        target_compile_options(${_FBSD_TARGET} PRIVATE "
                    '"SHELL:-include ${_PREINC}")'
                ),
                "    endif()",
                "endif()",
            ]
        )
    else:
        lines.extend(
            [
                'if(EXISTS "${_PREINC}")',
                "    if(FREEBSD_TARGET_DOS)",
                '        file(TO_NATIVE_PATH "${_PREINC}" _PRE_NAT)',
                '        target_compile_options(${_FBSD_TARGET} PRIVATE "-fi=${_PRE_NAT}")',
                "    elseif(MSVC)",
                '        target_compile_options(${_FBSD_TARGET} PRIVATE "/FI${_PREINC}")',
                "    else()",
                (
                    "        target_compile_options(${_FBSD_TARGET} PRIVATE "
                    '"SHELL:-include ${_PREINC}")'
                ),
                "    endif()",
                "endif()",
            ]
        )
    if spec.is_cxx:
        lines.extend(
            [
                'set(_CXX_PREINC "${FREEBSD_GEN_DIR}/include/freebsd_cxx_compat_preinclude.h")',
                'if(NOT FREEBSD_TARGET_DOS AND EXISTS "${_CXX_PREINC}")',
                "    if(MSVC)",
                (
                    "        target_compile_options(${_FBSD_TARGET} PRIVATE "
                    '"$<$<COMPILE_LANGUAGE:CXX>:/FI${_CXX_PREINC}>")'
                ),
                "    else()",
                (
                    "        target_compile_options(${_FBSD_TARGET} PRIVATE "
                    '"$<$<COMPILE_LANGUAGE:CXX>:SHELL:-include ${_CXX_PREINC}>")'
                ),
                "    endif()",
                "endif()",
            ]
        )
    msvc_cxx_opt = '"$<$<COMPILE_LANGUAGE:CXX>:/Zc:__cplusplus>" ' if spec.is_cxx else ""
    msvc_c_opt = '"$<$<COMPILE_LANGUAGE:C>:/Zc:__STDC__>" ' if spec.prog == "vacation" else ""
    lines.extend(
        [
            "if(FREEBSD_TARGET_DOS)",
            '    get_filename_component(_fbsd_ow_cc "${CMAKE_C_COMPILER}" NAME)',
            (
                "    if(FREEBSD_DOS_I86 "
                'OR CMAKE_SYSTEM_PROCESSOR STREQUAL "I86" '
                "OR CMAKE_SIZEOF_VOID_P EQUAL 2 "
                'OR _fbsd_ow_cc MATCHES "^wcl(\\\\.exe)?$")'
            ),
            (
                "        target_compile_options(${_FBSD_TARGET} PRIVATE "
                "-ml -zt=32 -zm -zc -os -d0 "
                '"$<$<COMPILE_LANGUAGE:C>:-zastd=c99>" '
                '"$<$<COMPILE_LANGUAGE:C>:-ze>" '
                '"$<$<COMPILE_LANGUAGE:C>:-aa>" '
                '"-wcd=201" "-wcd=202")'
            ),
            (
                "        target_link_options(${_FBSD_TARGET} PRIVATE "
                '"option" "stack=8192,eliminate")'
            ),
            "    else()",
            (
                "        target_compile_options(${_FBSD_TARGET} PRIVATE "
                "-zm -zc -os -d0 "
                '"$<$<COMPILE_LANGUAGE:C>:-zastd=c99>" '
                '"$<$<COMPILE_LANGUAGE:C>:-ze>" '
                '"$<$<COMPILE_LANGUAGE:C>:-aa>" '
                '"-wcd=201" "-wcd=202")'
            ),
            (
                "        target_link_options(${_FBSD_TARGET} PRIVATE "
                '"option" "stack=524288,eliminate")'
            ),
            "    endif()",
            "    unset(_fbsd_ow_cc)",
            "elseif(MSVC)",
            (
                "    target_compile_options(${_FBSD_TARGET} PRIVATE "
                f"{msvc_cxx_opt}{msvc_c_opt}"
                '"/wd4005" "/wd4244" "/wd4267" "/wd4716" "/wd4996")'
            ),
            '    target_link_options(${_FBSD_TARGET} PRIVATE "/STACK:8388608")',
            "else()",
            (
                "    target_compile_options(${_FBSD_TARGET} PRIVATE "
                '"-Wno-unused-parameter" "-Wno-sign-compare" '
                '"$<$<AND:$<COMPILE_LANGUAGE:C>,$<C_COMPILER_ID:Clang,AppleClang>>:'
                '-Wno-incompatible-function-pointer-types>" '
                '"$<$<AND:$<COMPILE_LANGUAGE:C>,$<C_COMPILER_ID:GNU>>:'
                '-Wno-incompatible-pointer-types>")'
            ),
            "endif()",
            "",
            "if(TARGET fbsd_libcompat)",
            "    target_link_libraries(${_FBSD_TARGET} PRIVATE fbsd_libcompat)",
            "endif()",
            "if(TARGET auto-win-msvc)",
            "    target_link_libraries(${_FBSD_TARGET} PRIVATE auto-win-msvc)",
            "endif()",
            "if(WIN32)",
            "    target_link_libraries(${_FBSD_TARGET} PRIVATE bcrypt ws2_32)",
            "endif()",
            "if(UNIX)",
            "    target_link_libraries(${_FBSD_TARGET} PRIVATE m $<$<PLATFORM_ID:Darwin>:resolv>)",
            "endif()",
        ]
    )

    for s3_target in spec.section3_targets:
        lines.extend(
            [
                f"if(TARGET {s3_target})",
                f"    target_link_libraries(${{_FBSD_TARGET}} PRIVATE {s3_target})",
                "endif()",
            ]
        )

    if spec.section3_targets:
        lines.extend(
            [
                "if(WIN32 AND FREEBSD_SECTION3_SHARED)",
                "    add_custom_command(TARGET ${_FBSD_TARGET} POST_BUILD",
                (
                    '        COMMAND "${CMAKE_COMMAND}" -E '
                    '"$<IF:$<BOOL:$<TARGET_RUNTIME_DLLS:${_FBSD_TARGET}>>,'
                    'copy_if_different,true>"'
                ),
                "            $<TARGET_RUNTIME_DLLS:${_FBSD_TARGET}>",
                (
                    '            "$<$<BOOL:$<TARGET_RUNTIME_DLLS:${_FBSD_TARGET}>>:'
                    '$<TARGET_FILE_DIR:${_FBSD_TARGET}>>"'
                ),
                "        COMMAND_EXPAND_LISTS",
                "    )",
                "endif()",
            ]
        )

    for alias in spec.links:
        alias_dos = dos_8_3_stem(alias)
        if alias_dos == alias:
            lines.extend(
                [
                    "add_custom_command(TARGET ${_FBSD_TARGET} POST_BUILD",
                    '    COMMAND "${CMAKE_COMMAND}" -E copy_if_different',
                    '        "$<TARGET_FILE:${_FBSD_TARGET}>"',
                    (
                        f'        "$<TARGET_FILE_DIR:${{_FBSD_TARGET}}>/'
                        f'{alias}${{CMAKE_EXECUTABLE_SUFFIX}}"'
                    ),
                    ")",
                ]
            )
        else:
            lines.extend(
                [
                    "if(NOT FREEBSD_TARGET_DOS)",
                    "    add_custom_command(TARGET ${_FBSD_TARGET} POST_BUILD",
                    '        COMMAND "${CMAKE_COMMAND}" -E copy_if_different',
                    '            "$<TARGET_FILE:${_FBSD_TARGET}>"',
                    (
                        f'            "$<TARGET_FILE_DIR:${{_FBSD_TARGET}}>/'
                        f'{alias}${{CMAKE_EXECUTABLE_SUFFIX}}"'
                    ),
                    "    )",
                    "endif()",
                ]
            )

    lines.extend(
        [
            "",
            f"install(TARGETS ${{_FBSD_TARGET}} RUNTIME DESTINATION bin COMPONENT {safe_id})",
            "install(TARGETS ${_FBSD_TARGET} RUNTIME DESTINATION bin COMPONENT suite)",
        ]
    )
    if spec.section3_targets:
        lines.extend(
            [
                "if(WIN32 AND FREEBSD_SECTION3_SHARED)",
                "    install(FILES $<TARGET_RUNTIME_DLLS:${_FBSD_TARGET}>",
                f"        DESTINATION bin COMPONENT {safe_id})",
                "endif()",
            ]
        )

    lines.extend(
        [
            "",
            "if(_FBSD_STANDALONE_BINARY)",
            "    include(CTest)",
            "    if(BUILD_TESTING)",
            "        if(FREEBSD_TARGET_DOS)",
            f"            add_test(NAME t_{dos_stem}",
            '                COMMAND "${CMAKE_COMMAND}" -E true',
            "            )",
            "        else()",
            f"            add_test(NAME {safe_id}_exists",
            '                COMMAND "${CMAKE_COMMAND}" -E true',
            "            )",
            "        endif()",
            "    endif()",
            f'    set(CPACK_PACKAGE_NAME "freebsd-usr-bin-{spec.prog}")',
            '    set(CPACK_PACKAGE_VERSION "${PROJECT_VERSION}")',
            "    include(CPack)",
            "endif()",
            "",
        ]
    )
    return LF.join(lines)


def generate_per_binary_cmake(
    spec: BinarySpec,
    repo_root: Path,
    freebsd_src: Path,
    generated_dir: Path,
) -> Path:
    """Write ``${FREEBSD_GEN_DIR}/per_binary/<prog>/CMakeLists.txt`` for ``spec``.

    Args:
        spec: Concrete ``BinarySpec`` to emit.
        repo_root: Root directory of ``freebsd-usr-bin-windows``.
        freebsd_src: Root directory of ``../freebsd-src``.
        generated_dir: Out-of-tree ``freebsd_generated`` directory.

    Returns:
        Resolved ``Path`` to the written ``CMakeLists.txt``.
    """
    content = render_per_binary_cmakelists(spec, repo_root, freebsd_src, generated_dir)
    out_file = (generated_dir / "per_binary" / spec.prog / "CMakeLists.txt").resolve()
    write_text_if_changed(out_file, content)
    return out_file


def emit_all_per_binary_cmake(
    binaries: Sequence[BinarySpec],
    repo_root: Path,
    freebsd_src: Path,
    generated_dir: Path,
) -> tuple[Path, tuple[Path, ...]]:
    """Emit ``per_binary/<prog>/CMakeLists.txt`` for all binaries and ``per_binary_subdirs.cmake``.

    Args:
        binaries: Sequence of all parsed ``BinarySpec`` items.
        repo_root: Root directory of ``freebsd-usr-bin-windows``.
        freebsd_src: Root directory of ``../freebsd-src``.
        generated_dir: Out-of-tree ``freebsd_generated`` directory.

    Returns:
        Tuple of ``(subdirs_cmake_path, tuple_of_per_binary_cmakelists_paths)``.
    """
    generated_dir.mkdir(parents=True, exist_ok=True)
    compilable = [b for b in binaries if b.sources or b.yacc_sources or b.lex_sources]
    written: list[Path] = []
    index_lines = [
        "# Automatically generated by scripts/per_binary_cmake.py",
        "set(FREEBSD_PER_BINARY_PROGS",
    ]
    for spec in compilable:
        index_lines.append(f'    "{spec.prog}"')
    index_lines.append(")")
    index_lines.append("")

    for spec in compilable:
        cm_path = generate_per_binary_cmake(spec, repo_root, freebsd_src, generated_dir)
        written.append(cm_path)
        safe_id = sanitize_applet_id(spec.prog)
        sub_src = _posix(cm_path.parent)
        index_lines.extend(
            [
                (
                    "if(NOT DEFINED FREEBSD_ENABLED_BINARIES "
                    f'OR "{spec.prog}" IN_LIST FREEBSD_ENABLED_BINARIES)'
                ),
                (
                    f'    add_subdirectory("{sub_src}" '
                    f'"${{CMAKE_BINARY_DIR}}/per_binary_build/{safe_id}")'
                ),
                "endif()",
            ]
        )

    index_path = (generated_dir / "per_binary_subdirs.cmake").resolve()
    write_text_if_changed(index_path, LF.join(index_lines) + LF)
    return index_path, tuple(written)

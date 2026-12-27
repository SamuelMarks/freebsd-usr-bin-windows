"""Unit and standalone CMake build tests for ``scripts.per_binary_cmake``."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.errors import ErrorCode, FreeBsdPortError
from scripts.parse_freebsd_usr_bin import BinarySpec
from scripts.per_binary_cmake import (
    AUTO_WIN_MSVC_CERTIFIED_TAG,
    LF,
    dos_8_3_stem,
    emit_all_per_binary_cmake,
    generate_per_binary_cmake,
    render_per_binary_cmakelists,
)
from scripts.script_applets import emit_all_script_applets
from scripts.stage_and_patch import sanitized_git_env


def test_render_per_binary_cmakelists_variants_and_errors(tmp_path: Path) -> None:
    """Verify C, C++, Yacc/Lex, Section 3 DLL, and alias link ``CMakeLists.txt`` generation.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    empty_spec = BinarySpec(
        prog="empty",
        subdir="empty",
        tier=1,
        is_cxx=False,
        sources=(),
        yacc_sources=(),
        lex_sources=(),
        generated_headers=(),
        include_dirs=(),
        compile_defs=(),
        raw_libs=(),
        section3_targets=(),
        links=(),
        scripts=(),
    )
    with pytest.raises(FreeBsdPortError) as exc_info:
        render_per_binary_cmakelists(empty_spec, tmp_path, tmp_path, tmp_path / "gen")
    assert exc_info.value.code is ErrorCode.CMAKE_EMIT_ERROR

    rich_c = tmp_path / "ar.c"
    rich_cxx = tmp_path / "extra.cc"
    rich_y = tmp_path / "acpyacc.y"
    rich_l = tmp_path / "acplex.l"
    for p in (rich_c, rich_cxx, rich_y, rich_l):
        p.write_text(f"int x;{LF}", encoding="utf-8")

    assert dos_8_3_stem("bzip2recover") == "bzip2rec"
    assert dos_8_3_stem("c++filt") == "cxxfilt"
    assert dos_8_3_stem("...") == "fbsdprog"

    rich_spec = BinarySpec(
        prog="ar",
        subdir="ar",
        tier=1,
        is_cxx=True,
        sources=(str(rich_c), str(rich_cxx)),
        yacc_sources=(str(rich_y),),
        lex_sources=(str(rich_l),),
        generated_headers=("y.tab.h",),
        include_dirs=(
            str(tmp_path / "sub_inc"),
            str(tmp_path / "contrib" / "pkgconf"),
            str(Path("/tmp")),
        ),
        compile_defs=("BSD_AR=1", "MAGIC='\"/usr/share/misc/magic\"'", r"RAW\ESC"),
        raw_libs=("archive", "elftc", "pkgconf"),
        section3_targets=("fbsd_libarchive", "fbsd_libelftc", "fbsd_libpkgconf"),
        links=("ranlib", "bzip2recover_alias"),
        scripts=(),
    )
    cm_file = generate_per_binary_cmake(rich_spec, tmp_path, tmp_path, tmp_path / "gen")
    unres_fbsd = tmp_path / "sub_inc" / ".."
    unres_txt = render_per_binary_cmakelists(rich_spec, tmp_path, unres_fbsd, tmp_path / "gen")
    assert '"${CMAKE_CURRENT_BINARY_DIR}/transformed_ar/sub_inc"' in unres_txt
    text = cm_file.read_text(encoding="utf-8")
    assert "LANGUAGES C CXX" in text
    assert "freebsd_compile_yacc_lex(" in text
    assert (
        'set(FREEBSD_REQUIRED_SECTION3_LIBS "fbsd_libarchive;fbsd_libelftc;fbsd_libpkgconf")'
        in text
    )
    assert '"${CMAKE_BINARY_DIR}/transformed_s3_fbsd_libpkgconf/contrib/pkgconf"' in text
    assert 'set(FREEBSD_GEN_INC "' in text
    assert "$<$<BOOL:${MSVC}>:_CRT_SECURE_NO_WARNINGS _CRT_RAND_S>" in text
    assert "$<$<BOOL:${MSVC}>:_CRT_RAND_S>" in text
    assert "cmake_policy(SET CMP0141 NEW)" in text
    assert 'set(AUTO_WIN_MSVC_UNICODE OFF CACHE BOOL "" FORCE)' in text
    assert "target_compile_features(${_FBSD_TARGET} PRIVATE c_std_11)" in text
    assert (
        "set_target_properties(${_FBSD_TARGET} PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED ON)"
    ) in text
    assert "target_compile_features(${_FBSD_TARGET} PRIVATE cxx_std_17)" in text
    assert (
        "set_target_properties(${_FBSD_TARGET} PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON)"
    ) in text
    assert "/Zc:__cplusplus" in text
    assert "add_compile_definitions(" not in text
    assert 'set(BUILD_TESTING OFF CACHE BOOL "" FORCE)' in text
    assert "option(FREEBSD_AUTO_WIN_MSVC_PREFER_LOCAL" in text
    assert (
        "set(FETCHCONTENT_UPDATES_DISCONNECTED_AUTO_WIN_MSVC "
        'OFF CACHE BOOL "Fetch certified auto_win_msvc revision" FORCE)'
    ) in text
    assert (
        'file(REMOVE "${CMAKE_BINARY_DIR}/CMakeFiles/fc-stamp/auto_win_msvc/update.stamp")' in text
    )
    assert AUTO_WIN_MSVC_CERTIFIED_TAG == "master"
    assert f"GIT_TAG {AUTO_WIN_MSVC_CERTIFIED_TAG}" in text
    assert "if(COMMAND auto_win_msvc_transform_sources AND _FBSD_AR_RAW_SOURCES)" in text
    assert '"--bsd-compat" "--passes=macros,gnu,c_lowering,msvc_port"' in text
    assert "AUTO_WIN_MSVC_BSD_PASSWD=1" in text
    assert 'SOURCE_ROOT "${_FBSD_REAL_SRC_DIR}"' in text
    assert "TRANSFORM_HEADERS" in text
    assert "freebsd_cxx_compat_preinclude.h" in text
    assert "GIT_REMOTE_UPDATE_STRATEGY CHECKOUT" in text
    assert "GIT_SHALLOW_FILE" in text
    assert "unset(ENV{${_fbsd_git_env}})" in text
    assert not re.search(r"\bGIT_SHALLOW\b", text)
    assert '"stack=8192,eliminate"' in text
    assert '"stack=524288,eliminate"' in text
    assert "TARGET_RUNTIME_DLLS" in text
    assert "ranlib${CMAKE_EXECUTABLE_SUFFIX}" in text
    assert "BSD_AR=1" in text
    assert "fbsd_strdefs_ar.h" in text

    # Also cover yacc-only (no lex) and lex-only (no yacc) branches
    yacc_only = BinarySpec(
        prog="find",
        subdir="find",
        tier=1,
        is_cxx=False,
        sources=(),
        yacc_sources=(str(rich_y),),
        lex_sources=(),
        generated_headers=(),
        include_dirs=(),
        compile_defs=(),
        raw_libs=(),
        section3_targets=(),
        links=(),
        scripts=(),
    )
    lex_only = BinarySpec(
        prog="colldef",
        subdir="colldef",
        tier=1,
        is_cxx=False,
        sources=(),
        yacc_sources=(),
        lex_sources=(str(rich_l),),
        generated_headers=(),
        include_dirs=(),
        compile_defs=(),
        raw_libs=(),
        section3_targets=(),
        links=(),
        scripts=(),
    )
    y_txt = render_per_binary_cmakelists(yacc_only, tmp_path, tmp_path, tmp_path / "gen")
    l_txt = render_per_binary_cmakelists(lex_only, tmp_path, tmp_path, tmp_path / "gen")
    assert "YACC_SOURCES" in y_txt and "LEX_SOURCES" not in y_txt
    assert "OUT_HEADERS_VAR _FBSD_FIND_CODEGEN_HEADERS" in y_txt
    assert "add_executable(${_FBSD_TARGET})" in y_txt
    assert (
        "target_sources(${_FBSD_TARGET} PRIVATE "
        "${_FBSD_FIND_ACTIVE_SOURCES} ${_FBSD_FIND_CODEGEN_HEADERS})" in y_txt
    )
    assert "LEX_SOURCES" in l_txt and "YACC_SOURCES" not in l_txt
    assert "target_sources(${_FBSD_TARGET} PRIVATE ${_FBSD_COLLDEF_ACTIVE_SOURCES})" in l_txt
    assert "/Zc:__cplusplus" not in y_txt
    assert "/wd4716" in y_txt
    assert "/Zc:__STDC__" not in y_txt

    vac_spec = BinarySpec(
        prog="bzip2recover",
        subdir="bzip2recover",
        tier=1,
        is_cxx=False,
        sources=(str(rich_c),),
        yacc_sources=(),
        lex_sources=(),
        generated_headers=(),
        include_dirs=(),
        compile_defs=(),
        raw_libs=(),
        section3_targets=(),
        links=(),
        scripts=(),
    )
    bzip2rec_txt = render_per_binary_cmakelists(vac_spec, tmp_path, tmp_path, tmp_path / "gen")
    assert 'OUTPUT_NAME "bzip2rec"' in bzip2rec_txt
    assert "add_test(NAME t_bzip2rec" in bzip2rec_txt

    vac2_spec = BinarySpec(
        prog="vacation",
        subdir="vacation",
        tier=1,
        is_cxx=False,
        sources=(str(rich_c),),
        yacc_sources=(),
        lex_sources=(),
        generated_headers=(),
        include_dirs=(),
        compile_defs=(),
        raw_libs=(),
        section3_targets=(),
        links=(),
        scripts=(),
    )
    vac_txt = render_per_binary_cmakelists(vac2_spec, tmp_path, tmp_path, tmp_path / "gen")
    assert "/Zc:__STDC__" in vac_txt


def test_standalone_per_binary_cmake_configure_build_and_ctest(tmp_path: Path) -> None:
    """Configure, build, and CTest an emitted ``per_binary/pagesize/CMakeLists.txt`` standalone.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    gen_dir = tmp_path / "freebsd_generated"
    dispatched = emit_all_script_applets(gen_dir)
    pagesize_c = dispatched["dispatchers/pagesize_main.c"]

    pagesize_spec = BinarySpec(
        prog="pagesize",
        subdir="pagesize",
        tier=6,
        is_cxx=False,
        sources=(str(pagesize_c),),
        yacc_sources=(),
        lex_sources=(),
        generated_headers=(),
        include_dirs=(str(pagesize_c.parent),),
        compile_defs=(),
        raw_libs=(),
        section3_targets=(),
        links=(),
        scripts=(),
    )
    repo_root = Path(__file__).resolve().parent.parent
    index_cmake, cm_files = emit_all_per_binary_cmake(
        [pagesize_spec],
        repo_root=repo_root,
        freebsd_src=tmp_path,
        generated_dir=gen_dir,
    )
    assert index_cmake.is_file()
    assert len(cm_files) == 1
    assert "add_subdirectory(" in index_cmake.read_text(encoding="utf-8")

    cmake_bin = shutil.which("cmake")
    ctest_bin = shutil.which("ctest")
    assert cmake_bin is not None and ctest_bin is not None

    standalone_build = tmp_path / "build_pagesize_standalone"
    cfg = subprocess.run(
        [
            cmake_bin,
            "-S",
            str(cm_files[0].parent),
            "-B",
            str(standalone_build),
            "-DFREEBSD_USE_AUTO_WIN_MSVC=OFF",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cfg.returncode == 0, f"Standalone cmake configure failed: {cfg.stderr}"

    bld = subprocess.run(
        [cmake_bin, "--build", str(standalone_build)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bld.returncode == 0, f"Standalone cmake build failed: {bld.stderr}"

    tst = subprocess.run(
        [ctest_bin, "--test-dir", str(standalone_build), "--output-on-failure"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert tst.returncode == 0, f"Standalone ctest failed: {tst.stderr}"

    built_bin = standalone_build / "bin" / "pagesize"
    run_res = subprocess.run([str(built_bin)], capture_output=True, text=True, check=False)
    assert run_res.returncode == 0 and run_res.stdout.strip().isdigit()


def test_auto_win_msvc_local_sibling_and_pinned_tag(tmp_path: Path) -> None:
    """Verify FetchContent auto-detects sibling ``../auto-win-msvc`` and checks out pinned tag.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    cmake_bin = shutil.which("cmake")
    git_bin = shutil.which("git")
    assert cmake_bin is not None and git_bin is not None

    clean_env = sanitized_git_env()
    cmake_poison_env = {
        **clean_env,
        "GIT_DIR": str(tmp_path / "poison.git"),
        "GIT_INDEX_FILE": str(tmp_path / "poison.index"),
    }

    remote = tmp_path / "awm_remote.git"
    work = tmp_path / "awm_work"
    subprocess.run(
        [git_bin, "init", "--bare", "-b", "master", str(remote)],
        check=True,
        capture_output=True,
        env=clean_env,
    )
    subprocess.run(
        [git_bin, "clone", str(remote), str(work)],
        check=True,
        capture_output=True,
        env=clean_env,
    )
    subprocess.run(
        [git_bin, "-C", str(work), "config", "user.email", "t@example.com"],
        check=True,
        env=clean_env,
    )
    subprocess.run(
        [git_bin, "-C", str(work), "config", "user.name", "Test"],
        check=True,
        env=clean_env,
    )

    def write_awm_cmakelists(target_dir: Path, rev_label: str) -> None:
        """Write a synthetic ``auto-win-msvc`` ``CMakeLists.txt`` reporting ``rev_label``.

        Args:
            target_dir: Directory to write ``CMakeLists.txt`` into.
            rev_label: Revision tag emitted via ``message(STATUS ...)``.
        """
        (target_dir / "CMakeLists.txt").write_text(
            LF.join(
                [
                    "cmake_minimum_required(VERSION 3.24)",
                    "project(auto_win_msvc LANGUAGES NONE)",
                    f'message(STATUS "SYNTH_AWM_REV={rev_label}")',
                    "",
                ]
            ),
            encoding="utf-8",
        )

    write_awm_cmakelists(work, "pinned_rev")
    subprocess.run([git_bin, "-C", str(work), "add", "."], check=True, env=clean_env)
    subprocess.run(
        [git_bin, "-C", str(work), "commit", "-m", "pinned_rev"],
        check=True,
        capture_output=True,
        env=clean_env,
    )
    pinned_sha = subprocess.run(
        [git_bin, "-C", str(work), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
        env=clean_env,
    ).stdout.strip()
    subprocess.run(
        [git_bin, "-C", str(work), "push", "origin", "master"],
        check=True,
        capture_output=True,
        env=clean_env,
    )

    synth_repo = tmp_path / "workspace" / "freebsd-usr-bin-windows"
    synth_repo.mkdir(parents=True)
    sibling_awm = tmp_path / "workspace" / "auto-win-msvc"
    sibling_awm.mkdir(parents=True)
    write_awm_cmakelists(sibling_awm, "local")

    gen_dir = tmp_path / "gen"
    dispatched = emit_all_script_applets(gen_dir)
    pagesize_c = dispatched["dispatchers/pagesize_main.c"]
    pagesize_spec = BinarySpec(
        prog="pagesize",
        subdir="pagesize",
        tier=6,
        is_cxx=False,
        sources=(str(pagesize_c),),
        yacc_sources=(),
        lex_sources=(),
        generated_headers=(),
        include_dirs=(str(pagesize_c.parent),),
        compile_defs=(),
        raw_libs=(),
        section3_targets=(),
        links=(),
        scripts=(),
    )
    cm_file = generate_per_binary_cmake(pagesize_spec, synth_repo, tmp_path, gen_dir)
    patched_cm = (
        cm_file.read_text(encoding="utf-8")
        .replace(
            "https://github.com/SamuelMarks/auto-win-msvc.git",
            remote.resolve().as_posix(),
        )
        .replace(f"GIT_TAG {AUTO_WIN_MSVC_CERTIFIED_TAG}", f"GIT_TAG {pinned_sha}")
    )
    cm_file.write_text(patched_cm, encoding="utf-8")

    bld_dir = tmp_path / "bld_awm_pinned"
    r_local = subprocess.run(
        [cmake_bin, "-S", str(cm_file.parent), "-B", str(bld_dir)],
        capture_output=True,
        text=True,
        check=False,
        env=cmake_poison_env,
    )
    assert r_local.returncode == 0 and "SYNTH_AWM_REV=local" in r_local.stdout

    r_pinned = subprocess.run(
        [
            cmake_bin,
            "-S",
            str(cm_file.parent),
            "-B",
            str(bld_dir),
            "-DFREEBSD_AUTO_WIN_MSVC_PREFER_LOCAL=OFF",
            "-DCMAKE_POLICY_DEFAULT_CMP0168=NEW",
        ],
        capture_output=True,
        text=True,
        check=False,
        env=cmake_poison_env,
    )
    assert r_pinned.returncode == 0 and "SYNTH_AWM_REV=pinned_rev" in r_pinned.stdout


def test_repository_cmake_files_forbid_globals(tmp_path: Path) -> None:
    """Verify repository and generated CMake files avoid global compiler/linker directives.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    repo_root = Path(__file__).resolve().parent.parent
    sample_c = tmp_path / "sample.c"
    sample_c.write_text(f"int main(void) {{ return 0; }}{LF}", encoding="utf-8")
    sample_spec = BinarySpec(
        prog="sample",
        subdir="sample",
        tier=1,
        is_cxx=True,
        sources=(str(sample_c),),
        yacc_sources=(),
        lex_sources=(),
        generated_headers=(),
        include_dirs=(str(tmp_path),),
        compile_defs=("SAMPLE=1",),
        raw_libs=(),
        section3_targets=("fbsd_libutil",),
        links=(),
        scripts=(),
    )
    generated_cm = generate_per_binary_cmake(sample_spec, repo_root, tmp_path, tmp_path / "gen")

    cmake_files = (
        repo_root / "CMakeLists.txt",
        repo_root / "CPackConfig.cmake",
        repo_root / "CPackSourceConfig.cmake",
        repo_root / "cmake" / "FreeBsdBootstrapTools.cmake",
        repo_root / "cmake" / "FreeBsdInternalLibs.cmake",
        repo_root / "cmake" / "GenerateFreeBsdHeaders.cmake",
        generated_cm,
    )
    forbidden_global_re = re.compile(
        r"^\s*("
        r"include_directories|link_directories|link_libraries|"
        r"add_compile_definitions|add_compile_options|add_definitions|add_link_options"
        r")\s*\("
        r"|\b("
        r"CMAKE_C_STANDARD|CMAKE_CXX_STANDARD|CMAKE_POSITION_INDEPENDENT_CODE|"
        r"CMAKE_C_FLAGS|CMAKE_CXX_FLAGS|CMAKE_EXE_LINKER_FLAGS|CMAKE_SHARED_LINKER_FLAGS|"
        r"CMAKE_WINDOWS_EXPORT_ALL_SYMBOLS|CMAKE_POLICY_VERSION_MINIMUM|"
        r"FREEBSD_HOST_STRFILE|FREEBSD_COMPILE_ET_DIR|FREEBSD_FILE_SRC_DIR"
        r")\b",
        re.MULTILINE,
    )
    for cm_path in cmake_files:
        content = cm_path.read_text(encoding="utf-8")
        assert forbidden_global_re.search(content) is None, f"Global directive in {cm_path}"

    root_text = (repo_root / "CMakeLists.txt").read_text(encoding="utf-8")
    s3_text = (repo_root / "cmake" / "FreeBsdInternalLibs.cmake").read_text(encoding="utf-8")
    assert "target_sources(" in root_text
    assert "target_compile_features(" in root_text
    assert "C_STANDARD 11 C_STANDARD_REQUIRED ON" in root_text
    assert "C_STANDARD 11 C_STANDARD_REQUIRED ON" in s3_text
    assert "target_include_directories(" in root_text
    assert "target_compile_definitions(" in root_text
    assert "target_compile_options(" in root_text
    assert "target_link_options(" in root_text
    assert "target_link_libraries(" in root_text
    assert f"GIT_TAG {AUTO_WIN_MSVC_CERTIFIED_TAG}" in root_text
    assert "if(COMMAND auto_win_msvc_transform_sources)" in root_text
    assert "if(COMMAND auto_win_msvc_transform_sources)" in s3_text
    assert '"--bsd-compat" "--passes=macros,gnu,c_lowering,msvc_port"' in root_text
    assert '"--bsd-compat" "--passes=macros,gnu,c_lowering,msvc_port"' in s3_text
    assert "AUTO_WIN_MSVC_BSD_PASSWD=1" in root_text
    assert "AUTO_WIN_MSVC_BSD_PASSWD=1" in s3_text
    assert "test_upstream_immutability" in root_text
    assert "TRANSFORM_HEADERS" in root_text
    assert "TRANSFORM_HEADERS" in s3_text


def test_repository_unpinned_master_and_zero_patch_invariants(tmp_path: Path) -> None:
    """Verify unpinned ``master`` ``auto-win-msvc`` and zero C/patch/string-replace invariants.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    repo_root = Path(__file__).resolve().parent.parent
    assert AUTO_WIN_MSVC_CERTIFIED_TAG == "master"

    ci_text = (repo_root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "repository: SamuelMarks/auto-win-msvc\n          ref: master" in ci_text
    assert re.search(r"auto-win-msvc[\s\S]{0,80}\b[0-9a-f]{40}\b", ci_text) is None
    assert '-DFREEBSD_SRC_DIR:PATH="%CD%/freebsd-src"' in ci_text
    assert '-DFETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC:PATH="%CD%/auto-win-msvc"' in ci_text
    assert 'build\\bin\\printf.exe "win-%%s"' in ci_text
    assert 'build\\bin\\printf.exe "win-%s"' not in ci_text
    assert "if errorlevel 1 exit /b 1" in ci_text

    root_cm_text = (repo_root / "CMakeLists.txt").read_text(encoding="utf-8")
    s3_cm_text = (repo_root / "cmake" / "FreeBsdInternalLibs.cmake").read_text(encoding="utf-8")
    assert 'file(TO_CMAKE_PATH "${FREEBSD_SRC_DIR}"' in root_cm_text
    assert 'file(TO_CMAKE_PATH "${FETCHCONTENT_SOURCE_DIR_AUTO_WIN_MSVC}"' in root_cm_text
    assert 'file(TO_CMAKE_PATH "${_HDR}" _HDR_CMAKE)' in s3_cm_text

    sample_c = tmp_path / "sample_inv.c"
    sample_c.write_text(f"int main(void) {{ return 0; }}{LF}", encoding="utf-8")
    sample_spec = BinarySpec(
        prog="sample_inv",
        subdir="sample_inv",
        tier=1,
        is_cxx=False,
        sources=(str(sample_c),),
        yacc_sources=(),
        lex_sources=(),
        generated_headers=(),
        include_dirs=(str(tmp_path),),
        compile_defs=(),
        raw_libs=(),
        section3_targets=(),
        links=(),
        scripts=(),
    )
    generated_cm = generate_per_binary_cmake(sample_spec, repo_root, tmp_path, tmp_path / "gen")

    cmake_replace_re = re.compile(r"string\s*\(\s*(?:REGEX\s+)?REPLACE\b", re.IGNORECASE)
    cmake_targets = (
        repo_root / "CMakeLists.txt",
        repo_root / "CPackConfig.cmake",
        repo_root / "CPackSourceConfig.cmake",
        *sorted((repo_root / "cmake").glob("*.cmake")),
        generated_cm,
    )
    for cm_path in cmake_targets:
        cm_text = cm_path.read_text(encoding="utf-8")
        assert cmake_replace_re.search(cm_text) is None, f"string(REPLACE) found in {cm_path}"

    script_files = tuple(sorted((repo_root / "scripts").glob("*.py")))
    assert len(script_files) > 0
    for py_path in script_files:
        py_text = py_path.read_text(encoding="utf-8")
        assert ".replace(" not in py_text, f".replace() found in {py_path}"
        assert "re.sub(" not in py_text, f"re.sub() found in {py_path}"

    for ext in ("*.c", "*.h", "*.patch", "*.diff"):
        for sub in ("cmake", "scripts", "tests", ".github"):
            assert tuple((repo_root / sub).rglob(ext)) == ()
        assert tuple(repo_root.glob(ext)) == ()

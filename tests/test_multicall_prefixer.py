"""Unit and C compilation tests for ``scripts.multicall_prefixer``."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.errors import ErrorCode, FreeBsdPortError
from scripts.multicall_prefixer import (
    BS,
    LF,
    generate_multicall_dispatcher_c,
    sanitize_applet_id,
    stage_multicall_applet,
)


def test_sanitize_and_stage_error_branches(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify identifier sanitization and error branches of ``stage_multicall_applet``.

    Args:
        monkeypatch: Pytest monkeypatch fixture.
        tmp_path: Pytest temporary directory fixture.
    """
    assert sanitize_applet_id("ssh-copy-id") == "ssh_copy_id"
    assert sanitize_applet_id("9base") == "app_9base"
    with pytest.raises(FreeBsdPortError) as exc_id:
        sanitize_applet_id("---")
    assert exc_id.value.code is ErrorCode.CODEGEN_FAILURE

    with pytest.raises(FreeBsdPortError) as exc_empty:
        stage_multicall_applet("demo", [tmp_path / "missing.c"], tmp_path / "out")
    assert exc_empty.value.code is ErrorCode.SOURCE_TREE_NOT_FOUND

    valid_c = tmp_path / "demo.c"
    valid_c.write_text(f"int main(void) {{ return 0; }}{LF}", encoding="utf-8")

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(FreeBsdPortError) as exc_no_cmake:
        stage_multicall_applet("demo", [valid_c], tmp_path / "out")
    assert exc_no_cmake.value.code is ErrorCode.CODEGEN_FAILURE

    bad_c = tmp_path / "broken.c"
    bad_c.write_text(f"int main(void) {{{LF}", encoding="utf-8")
    false_bin = shutil.which("false") or "/usr/bin/false"
    with pytest.raises(FreeBsdPortError) as exc_fail:
        stage_multicall_applet("demo", [bad_c], tmp_path / "out", cmake_bin=false_bin)
    assert exc_fail.value.code is ErrorCode.CODEGEN_FAILURE


def test_multicall_compile_two_colliding_multifile_applets(tmp_path: Path) -> None:
    """Compile two multi-file applets with colliding globals/functions into one binary.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    alpha_dir = tmp_path / "src_alpha"
    beta_dir = tmp_path / "src_beta"
    alpha_dir.mkdir()
    beta_dir.mkdir()

    for idx_val, d_path, mult in ((1, alpha_dir, 10), (2, beta_dir, 100)):
        (d_path / "common.h").write_text(
            LF.join(
                [
                    "#ifndef COMMON_H_",
                    "#define COMMON_H_",
                    "struct cfg { int usage; };",
                    "extern int vflag;",
                    "void usage(void);",
                    "int compute(int x);",
                    "#endif",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        (d_path / "helper.c").write_text(
            LF.join(
                [
                    "#include <stdio.h>",
                    '#include "common.h"',
                    f"int vflag = {idx_val};",
                    "void usage(void) {",
                    f'    printf("usage-{idx_val}{BS}n");',
                    "}",
                    "int compute(int x) {",
                    "    struct cfg c;",
                    "    c.usage = 0;",
                    f"    return x * {mult} + vflag + c.usage;",
                    "}",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        main_sig = "int main(void) {" if idx_val == 1 else "int main(int argc, char *argv[]) {"
        main_body = (
            [
                "#include <stdio.h>",
                '#include "common.h"',
                main_sig,
                f'    printf("%d{BS}n", compute(3));',
                "    return 0;",
                "}",
                "",
            ]
            if idx_val == 1
            else [
                "#include <stdio.h>",
                "#include <unistd.h>",
                '#include "common.h"',
                main_sig,
                "    int ch;",
                '    while ((ch = getopt(argc, argv, "v")) != -1) {',
                "        if (ch == 'v') vflag = 9;",
                "    }",
                f'    printf("%d:%s{BS}n", compute(3), argv[optind] ? argv[optind] : "none");',
                "    return 0;",
                "}",
                "",
            ]
        )
        (d_path / "main.c").write_text(LF.join(main_body), encoding="utf-8")

    applets_out = tmp_path / "applets"
    hdr_a, staged_a = stage_multicall_applet(
        "alpha",
        [alpha_dir / "helper.c", alpha_dir / "main.c"],
        applets_out,
    )
    hdr_b, staged_b = stage_multicall_applet(
        "beta",
        [beta_dir / "helper.c", beta_dir / "main.c"],
        applets_out,
    )
    assert hdr_a.is_file() and hdr_b.is_file()

    disp_c = tmp_path / "freebsd_multicall_main.c"
    disp_c.write_text(
        generate_multicall_dispatcher_c(
            ["alpha", "beta"],
            alias_links={"beta_alias": "beta", "alpha": "alpha"},
            total_entries=280,
        ),
        encoding="utf-8",
    )

    cc_bin = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    assert cc_bin is not None
    multicall_bin = tmp_path / "freebsd-usr-bin"
    comp = subprocess.run(
        [
            cc_bin,
            "-Wall",
            "-Wextra",
            "-Werror",
            *[str(p) for p in (*staged_a, *staged_b, disp_c)],
            "-o",
            str(multicall_bin),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert comp.returncode == 0, f"Multicall compile failed: {comp.stderr}"

    res_a = subprocess.run(
        [str(multicall_bin), "alpha"], capture_output=True, text=True, check=False
    )
    assert res_a.returncode == 0 and res_a.stdout.strip() == "31"

    res_b = subprocess.run(
        [str(multicall_bin), "beta_alias", "-v", "arg1"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_b.returncode == 0 and res_b.stdout.strip() == "309:arg1"

    res_ver = subprocess.run(
        [str(multicall_bin), "--version"], capture_output=True, text=True, check=False
    )
    assert res_ver.returncode == 0 and "280 entries" in res_ver.stdout

    res_list = subprocess.run(
        [str(multicall_bin), "--list"], capture_output=True, text=True, check=False
    )
    assert "beta_alias" in res_list.stdout

    exe_link = tmp_path / "alpha.exe"
    exe_link.symlink_to(multicall_bin)
    res_link = subprocess.run([str(exe_link)], capture_output=True, text=True, check=False)
    assert res_link.returncode == 0 and res_link.stdout.strip() == "31"

"""工具链解析测试：五种状态、path_prepend 定位、activate 前缀、安装建议。"""

from __future__ import annotations

import pathlib
import sys

import pytest

from embsite.toolchain import (
    Toolchain,
    current_platform,
    discover_lock,
    install_plan,
    load_lock,
    resolve,
)

EXAMPLES = pathlib.Path(__file__).parent.parent / "examples" / "lock"
PLAT = current_platform()


def _exe_name(tool: str) -> str:
    return f"{tool}.exe" if PLAT == "win32" else tool


def test_load_example_lock() -> None:
    tcs = load_lock(EXAMPLES / "wsl-zephyr.yaml")
    names = {tc.name for tc in tcs}
    assert {"zephyr-4.4", "zephyr-sdk", "openocd"} <= names
    zephyr = next(tc for tc in tcs if tc.name == "zephyr-4.4")
    assert zephyr.platform == ("linux",)
    assert zephyr.env["ZEPHYR_SDK_INSTALL_DIR"].endswith("zephyr-sdk-1.0.1")


def test_declared_via_venv(tmp_path) -> None:
    """venv 声明能定位到 <venv>/bin/<tool>，并注入 VIRTUAL_ENV 与 PATH。"""
    venv = tmp_path / "venv"
    bindir = venv / ("Scripts" if PLAT == "win32" else "bin")
    bindir.mkdir(parents=True)
    (bindir / _exe_name("west")).write_text("", encoding="utf-8")

    tc = Toolchain(name="z", provides=("west",), venv=str(venv))
    r = resolve("west", [tc], PLAT)
    assert r.state == "declared"
    assert r.path and pathlib.Path(r.path).is_file()
    assert r.env["VIRTUAL_ENV"] == str(venv)


def test_stale_when_path_missing(tmp_path) -> None:
    """声明了但路径不存在 —— 必须报 stale，且提示改路径而不是重装。"""
    tc = Toolchain(name="z", provides=("west",), venv=str(tmp_path / "gone"))
    r = resolve("west", [tc], PLAT)
    assert r.state == "stale"
    assert "别重装" in r.note


def test_other_platform_is_not_missing() -> None:
    """在 Windows 上读 linux 条目，不能报 missing（否则会误导人重装）。"""
    other = "linux" if PLAT != "linux" else "win32"
    tc = Toolchain(name="z", provides=("west",), platform=(other,), venv="/nope")
    r = resolve("west", [tc], PLAT)
    assert r.state == "other-platform"
    assert "不算缺失" in r.note


def test_path_prepend_participates_in_lookup(tmp_path) -> None:
    """只声明 provides + path_prepend 就该能找到（SDK 有 35 条工具链都不在 PATH 上）。"""
    tools = tmp_path / "sdk" / "gnu" / "arm-zephyr-eabi" / "bin"
    tools.mkdir(parents=True)
    exe = tools / _exe_name("arm-zephyr-eabi-gcc")
    exe.write_text("", encoding="utf-8")

    tc = Toolchain(
        name="sdk",
        provides=("arm-zephyr-eabi-gcc",),
        path_prepend=(str(tools),),
    )
    r = resolve("arm-zephyr-eabi-gcc", [tc], PLAT)
    assert r.state == "on-path"
    assert r.path and pathlib.Path(r.path).samefile(exe)


def test_activate_gives_argv_prefix(tmp_path) -> None:
    """activate 类工具链给的是自包含调用前缀，不依赖任何 shell 配置。"""
    script = tmp_path / "export.sh"
    script.write_text("export IDF_PATH=/x\n", encoding="utf-8")
    tc = Toolchain(name="esp", provides=("idf.py",), activate=str(script))
    r = resolve("idf.py", [tc], PLAT)
    assert r.state == "declared"
    assert r.argv_prefix[:2] == ("bash", "-c")
    assert str(script) in r.argv_prefix[2]
    assert 'exec "$@"' in r.argv_prefix[2]


def test_activate_script_missing_is_stale(tmp_path) -> None:
    tc = Toolchain(name="esp", provides=("idf.py",), activate=str(tmp_path / "nope.sh"))
    assert resolve("idf.py", [tc], PLAT).state == "stale"


def test_missing_gets_install_plan() -> None:
    r = resolve("definitely-not-a-real-tool-xyz", [], PLAT)
    assert r.state == "missing"
    assert install_plan("definitely-not-a-real-tool-xyz", PLAT) == []
    assert install_plan("west", PLAT)  # 已知工具要有建议


def test_discover_lock(tmp_path) -> None:
    assert discover_lock(tmp_path) is None
    (tmp_path / "embsite.lock.yaml").write_text("toolchains: {}\n", encoding="utf-8")
    assert discover_lock(tmp_path) == tmp_path / "embsite.lock.yaml"


def test_python_is_always_resolvable() -> None:
    """用一个一定存在的可执行文件证明 declared 分支。"""
    tc = Toolchain(name="py", provides=("python",), executable=sys.executable)
    r = resolve("python", [tc], PLAT)
    assert r.state == "declared"

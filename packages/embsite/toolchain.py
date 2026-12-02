"""工具链解析：embsite 只记"东西在哪"，不装、不打包、不托管。

分工原则（作者定，2026-12-02）：

| 类别 | 例子 | embsite 的态度 |
|---|---|---|
| 重工具链 | Zephyr SDK / west、ESP-IDF、Keil、IAR、PlatformIO、STM32Cube | **只在 lock 里记路径与环境变量**；装不装、怎么装是使用者的事 |
| 协议实现 | Modbus PDU、CRC、字节序、SWD 命令序列 | **自己实现**（轻、且是核心价值） |
| 自身依赖 | pyserial / pymodbus | pip 可选 extra，缺了就 exit 30 并给命令 |

所以 `embsite.lock.yaml` 里**只有路径和变量**，没有下载源、没有版本校验和、没有安装器。
（R-08 里叫 `bench.lock`；项目已把 bench 改名为 site，正式名用 embsite.lock，仍兼容旧名。）

解析结果的五种状态 —— 比评审 R-31 提的三态多两个，因为这两种情况给错建议最坑人：

    on-path        在 PATH 上，直接用
    declared       lock 里声明了，且路径真实存在（优先于 PATH）
    stale          lock 里声明了，但那个路径已经不存在 → 声明过期，不要建议重装
    other-platform lock 里声明的是别的平台（比如在 Windows 上读 linux 条目）→ 不适用，不是缺失
    missing        既没声明也不在 PATH 上 → 这时才该给安装命令
"""

from __future__ import annotations

import os
import pathlib
import shutil
import sys
from dataclasses import dataclass, field
from typing import Any, Iterable

from .contract.errors import EmbsiteError
from .contract.exits import Exit
from .site.loader import parse_text

#: 自动发现顺序。旧名 bench.lock 保留兼容（R-08 的措辞）。
LOCK_FILENAMES = (
    "embsite.lock.yaml",
    "embsite.lock.yml",
    "embsite.lock.json",
    "bench.lock.yaml",
    "bench.lock.yml",
    "bench.lock.json",
)

_STATE_ORDER = {"declared": 0, "on-path": 1, "other-platform": 2, "stale": 3, "missing": 4}


def current_platform() -> str:
    """归一化成 lock 里使用的三个标记。"""
    if sys.platform.startswith("win"):
        return "win32"
    if sys.platform.startswith("darwin"):
        return "darwin"
    return "linux"


def _expand(p: str) -> str:
    return os.path.expanduser(os.path.expandvars(p))


@dataclass(frozen=True)
class Toolchain:
    """一条工具链声明。全部字段都是"在哪"，没有"替你装"。"""

    name: str
    provides: tuple[str, ...]
    platform: tuple[str, ...] | None = None
    executable: str | None = None
    venv: str | None = None
    activate: str | None = None
    shell: str = "bash"
    path_prepend: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    version: str | None = None
    source: str = ""


@dataclass(frozen=True)
class Resolution:
    tool: str
    state: str
    path: str | None = None
    toolchain: str | None = None
    platform: str = ""
    argv_prefix: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "tool": self.tool,
            "state": self.state,
            "path": self.path,
            "platform": self.platform,
        }
        if self.toolchain:
            d["toolchain"] = self.toolchain
        if self.note:
            d["note"] = self.note
        return d


# ---------------------------------------------------------------- 读 lock
def discover_lock(cwd: str | os.PathLike[str] | None = None) -> pathlib.Path | None:
    base = pathlib.Path(cwd or os.getcwd())
    for name in LOCK_FILENAMES:
        p = base / name
        if p.is_file():
            return p
    return None


def load_lock(path: str | os.PathLike[str]) -> list[Toolchain]:
    p = pathlib.Path(path)
    if not p.is_file():
        raise EmbsiteError(
            code="USAGE",
            message=f"lock 文件不存在：{p}",
            hint=f"可用名字：{', '.join(LOCK_FILENAMES)}",
            exit_code=Exit.USAGE,
        )
    fmt = "json" if p.suffix.lower() == ".json" else "yaml"
    data = parse_text(p.read_text(encoding="utf-8"), fmt)
    if not isinstance(data, dict):
        raise EmbsiteError(code="USAGE", message="lock 顶层必须是 mapping")

    raw_tcs = data.get("toolchains") or {}
    if not isinstance(raw_tcs, dict):
        raise EmbsiteError(
            code="USAGE", message="`toolchains:` 必须是 mapping（名字 -> 声明）"
        )

    out: list[Toolchain] = []
    for name, raw in raw_tcs.items():
        if not isinstance(raw, dict):
            raise EmbsiteError(
                code="USAGE", message=f"toolchains.{name} 必须是 mapping"
            )
        plat = raw.get("platform")
        platforms = None
        if plat is not None:
            platforms = (plat,) if isinstance(plat, str) else tuple(plat)
        provides = raw.get("provides") or [name]
        out.append(
            Toolchain(
                name=str(name),
                provides=tuple(str(x) for x in provides),
                platform=platforms,
                executable=raw.get("executable"),
                venv=raw.get("venv"),
                activate=raw.get("activate"),
                shell=str(raw.get("shell", "bash")),
                path_prepend=tuple(str(x) for x in (raw.get("path_prepend") or [])),
                env={str(k): str(v) for k, v in (raw.get("env") or {}).items()},
                version=raw.get("version"),
                source=str(p),
            )
        )
    return out


# ---------------------------------------------------------------- 解析
def _bin_path(tc: Toolchain, tool: str, platform: str) -> str | None:
    if tc.executable:
        return _expand(tc.executable)
    if tc.venv:
        venv = _expand(tc.venv)
        if platform == "win32":
            return str(pathlib.Path(venv) / "Scripts" / f"{tool}.exe")
        return str(pathlib.Path(venv) / "bin" / tool)
    return None


def _env_for(tc: Toolchain, platform: str) -> dict[str, str]:
    env = {k: _expand(v) for k, v in tc.env.items()}
    if tc.venv:
        venv = _expand(tc.venv)
        env.setdefault("VIRTUAL_ENV", venv)
        env["PATH"] = venv + (("\\Scripts" if platform == "win32" else "/bin"))
    return env


def _argv_prefix(tc: Toolchain) -> tuple[str, ...]:
    """需要先激活某个环境时的调用前缀。

    Zephyr/ESP-IDF 这类工具链的激活脚本会算出一堆变量，无法用纯声明表达。
    这时我们不"实现它的环境"，也不改用户的 shell 配置 ——
    而是给出一条**自包含**的调用前缀：`bash -lc 'source 激活脚本; exec "$@"' -- west build …`
    这样 agent 的调用与人在终端里敲的命令走同一条路径，且不影响任何交互式配置。
    """
    if not tc.activate:
        return ()
    script = _expand(tc.activate)
    if tc.shell == "powershell":
        return (
            "powershell",
            "-NoProfile",
            "-Command",
            f'& {{{script}}}; & $args[0] $args[1..($args.Count-1)]',
        )
    return ("bash", "-c", f'set -e; source "{script}" >/dev/null 2>&1; exec "$@"', "--")


def _which_with_path(tool: str, tc: Toolchain, platform: str) -> str | None:
    """按 path_prepend + 系统 PATH 的顺序找可执行文件。

    path_prepend 必须参与**定位**，而不只是进 env：
    Zephyr SDK 装了 35 条工具链，谁都不在 PATH 上，
    声明一行 `path_prepend: <sdk>/gnu/arm-zephyr-eabi/bin` 就该能直接找到。
    """
    exts = ("", ".exe", ".bat", ".cmd") if platform == "win32" else ("",)
    dirs = [_expand(p) for p in tc.path_prepend]
    dirs.append("")  # 末尾代表系统 PATH 本身
    for d in dirs:
        if not d:
            found = shutil.which(tool)
            if found:
                return found
            continue
        for ext in exts:
            cand = pathlib.Path(d) / f"{tool}{ext}"
            if cand.is_file():
                return str(cand)
    return None


def resolve(
    tool: str,
    toolchains: Iterable[Toolchain],
    platform: str | None = None,
) -> Resolution:
    platform = platform or current_platform()
    declared = [tc for tc in toolchains if tool in tc.provides]

    if declared:
        applicable = [tc for tc in declared if tc.platform is None or platform in tc.platform]
        if not applicable:
            names = sorted({p for tc in declared for p in (tc.platform or ())})
            return Resolution(
                tool=tool,
                state="other-platform",
                platform=platform,
                toolchain=declared[0].name,
                note=f"仅在 {names} 上声明；本机是 {platform}，因此不算缺失",
            )
        tc = applicable[0]
        path = _bin_path(tc, tool, platform)
        env = _env_for(tc, platform)
        prefix = _argv_prefix(tc)
        if path:
            if pathlib.Path(path).exists():
                return Resolution(
                    tool=tool,
                    state="declared",
                    path=path,
                    toolchain=tc.name,
                    platform=platform,
                    argv_prefix=prefix,
                    env=env,
                )
            return Resolution(
                tool=tool,
                state="stale",
                path=path,
                toolchain=tc.name,
                platform=platform,
                note=f"lock 里声明了 {tc.name}，但 {path} 不存在 —— 声明过期，别重装，改路径",
            )
        if tc.activate:
            script = _expand(tc.activate)
            if not pathlib.Path(script).exists():
                return Resolution(
                    tool=tool,
                    state="stale",
                    path=script,
                    toolchain=tc.name,
                    platform=platform,
                    note=f"lock 里声明的激活脚本 {script} 不存在 —— 改路径，别重装",
                )
            return Resolution(
                tool=tool,
                state="declared",
                path=None,
                toolchain=tc.name,
                platform=platform,
                argv_prefix=prefix,
                env=env,
                note=f"通过激活脚本 {script} 提供",
            )
        # 只声明了 provides、没给路径：语义是"这个工具我关心，去 path_prepend / PATH 上找"
        found = _which_with_path(tool, tc, platform)
        if found:
            return Resolution(
                tool=tool,
                state="on-path",
                path=found,
                toolchain=tc.name,
                platform=platform,
                env=env,
            )
        return Resolution(
            tool=tool,
            state="missing",
            toolchain=tc.name,
            platform=platform,
            note=f"{tc.name} 只声明了 provides、未给路径，且 PATH 上也没有",
        )

    found = shutil.which(tool)
    if found:
        return Resolution(tool=tool, state="on-path", path=found, platform=platform)
    return Resolution(tool=tool, state="missing", platform=platform)


def resolve_all(
    tools: Iterable[str],
    toolchains: Iterable[Toolchain],
    platform: str | None = None,
) -> list[Resolution]:
    tcs = list(toolchains)
    return sorted(
        (resolve(t, tcs, platform) for t in tools),
        key=lambda r: (_STATE_ORDER.get(r.state, 9), r.tool),
    )


def declared_tools(toolchains: Iterable[Toolchain]) -> list[str]:
    out: list[str] = []
    for tc in toolchains:
        for p in tc.provides:
            if p not in out:
                out.append(p)
    return out


# ---------------------------------------------------------------- 安装建议
#: 只给命令，不执行。资料来源是各工具的官方安装方式，不承诺版本。
INSTALL_PLANS: dict[str, dict[str, list[str]]] = {
    "west": {
        "win32": ["pipx install west"],
        "linux": ["pipx install west"],
        "darwin": ["pipx install west"],
    },
    "openocd": {
        "win32": ["winget install OpenOCD"],
        "linux": ["sudo apt install openocd"],
        "darwin": ["brew install openocd"],
    },
    "pyocd": {
        "win32": ["pipx install pyocd"],
        "linux": ["pipx install pyocd"],
        "darwin": ["pipx install pyocd"],
    },
    "pio": {
        "win32": ["pipx install platformio"],
        "linux": ["pipx install platformio"],
        "darwin": ["pipx install platformio"],
    },
    "idf.py": {
        "win32": ["按 ESP-IDF 官方文档：git clone 后运行 install.bat"],
        "linux": ["按 ESP-IDF 官方文档：git clone 后运行 install.sh"],
        "darwin": ["按 ESP-IDF 官方文档：git clone 后运行 install.sh"],
    },
    "uv4": {
        "win32": ["安装 Keil MDK（GUI 安装器，embsite 不代跑）"],
    },
}


def install_plan(tool: str, platform: str | None = None) -> list[str]:
    platform = platform or current_platform()
    table = INSTALL_PLANS.get(tool.lower())
    if not table:
        return []
    return list(table.get(platform) or table.get("linux") or [])

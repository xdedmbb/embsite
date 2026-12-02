"""无硬件自检（docs/ARCHITECTURE.md §9）。

设计要求：只装 Python（无任何 pip 包）就能跑。
所以这里全部用**内存 dict**，不读文件、不依赖 PyYAML。
每一份坏样例都精确对应一个 TOPO_* 错误码，等价于评审 W1 验收里的"10 份坏 yaml"，
只是载体从文件换成了 dict —— 同一批场景另有 fixtures/bad/*.yaml 供人类与 CI 读。
"""

from __future__ import annotations

from typing import Any

from .contract.exits import Exit
from .site.loader import build_site
from .site.validate import validate

#: 最小可用现场：host → 探针 → MCU 的 SWD
GOOD_SITE: dict[str, Any] = {
    "site": "minimal",
    "nodes": {
        "host": {"kind": "host"},
        "stl": {"kind": "probe", "backend": "stlink"},
        "mcu": {"kind": "mcu", "ports": {"swd": {"role": "slave"}}},
    },
    "links": [
        {"id": "usb-dbg", "a": "host", "b": "stl"},
        {
            "id": "swd",
            "a": "stl",
            "b": "mcu.swd",
            "physical": {"transport": "swd"},
            "protocol": {"name": "cmsis-dap", "speed_khz": 4000},
            "services": ["flash", "reset", "mem"],
        },
    ],
}


def _base() -> dict[str, Any]:
    """在 GOOD_SITE 上做浅拷贝，供各坏样例改一处。"""
    import copy

    return copy.deepcopy(GOOD_SITE)


#: (用例名, 期望命中的 error.code, 站点定义)
CASES: list[tuple[str, str, dict[str, Any]]] = []


def case(name: str, code: str, site: dict[str, Any]) -> None:
    CASES.append((name, code, site))


# ---------------------------------------------------------------- 结构类
_no_host = _base()
del _no_host["nodes"]["host"]
_no_host["links"] = [
    {"id": "swd", "a": "stl", "b": "mcu.swd", "services": ["flash"]},
]
case("no_host", "TOPO_NO_HOST", _no_host)

_orphan_node = _base()
_orphan_node["nodes"]["spare"] = {"kind": "device"}
case("orphan_node", "TOPO_ORPHAN_NODE", _orphan_node)

_orphan_port = _base()
_orphan_port["nodes"]["mcu"]["ports"]["usart0"] = {"role": "slave", "baud": 115200}
case("orphan_port", "TOPO_ORPHAN_PORT", _orphan_port)

_unknown_ep = _base()
_unknown_ep["links"][1]["b"] = "mcu.nosuch"
case("unknown_endpoint", "TOPO_UNKNOWN_ENDPOINT", _unknown_ep)

# ---------------------------------------------------------------- 总线类（R-01）
_dual_master = {
    "site": "dual",
    "nodes": {
        "host": {"kind": "host"},
        "plc": {"kind": "plc", "ports": {"rs485": {"role": "master", "baud": 19200}}},
        "rig": {"kind": "device", "ports": {"rs485": {"role": "master", "baud": 19200}}},
    },
    "links": [
        {"id": "to-plc", "a": "host", "b": "plc", "services": ["read"]},
        {
            "id": "bus",
            "a": "plc.rs485",
            "b": "rig.rs485",
            "physical": {"transport": "rs485", "segment": "rs485_1", "baud": 19200},
            "services": ["read"],
        },
    ],
}
case("dual_master", "TOPO_DUAL_MASTER", _dual_master)

_param_mismatch = {
    "site": "mismatch",
    "nodes": {
        "host": {"kind": "host"},
        "mcu": {"kind": "mcu", "ports": {"usart0": {"role": "slave", "baud": 115200}}},
    },
    "links": [
        {
            "id": "vcp",
            "a": "host",
            "b": "mcu.usart0",
            "physical": {"transport": "usb", "baud": 9600},
            "services": ["console"],
        }
    ],
}
case("param_mismatch", "TOPO_PARAM_MISMATCH", _param_mismatch)

_dup_slave = {
    "site": "dup-slave",
    "nodes": {
        "host": {"kind": "host"},
        "plc": {"kind": "plc", "ports": {"rs485": {"role": "master", "baud": 19200}}},
        "vfd": {"kind": "device", "ports": {"rs485": {"role": "slave", "baud": 19200, "slave_id": 5}}},
        "meter": {"kind": "device", "ports": {"rs485": {"role": "slave", "baud": 19200, "slave_id": 5}}},
    },
    "links": [
        {"id": "to-plc", "a": "host", "b": "plc", "services": ["read"]},
        {
            "id": "bus-vfd",
            "a": "plc.rs485",
            "b": "vfd.rs485",
            "physical": {"transport": "rs485", "segment": "rs485_1", "baud": 19200},
            "services": ["read"],
        },
        {
            "id": "bus-meter",
            "a": "plc.rs485",
            "b": "meter.rs485",
            "physical": {"transport": "rs485", "segment": "rs485_1", "baud": 19200},
            "services": ["read"],
        },
    ],
}
case("duplicate_slave_id", "TOPO_DUPLICATE_SLAVE_ID", _dup_slave)

_ip_conflict = {
    "site": "ip",
    "nodes": {
        "host": {"kind": "host"},
        "plc_a": {"kind": "plc", "ports": {"eth0": {"role": "slave", "ip": "192.168.1.10"}}},
        "plc_b": {"kind": "plc", "ports": {"eth0": {"role": "slave", "ip": "192.168.1.10"}}},
    },
    "links": [
        {"id": "eth-a", "a": "host", "b": "plc_a.eth0", "services": ["read"]},
        {"id": "eth-b", "a": "host", "b": "plc_b.eth0", "services": ["read"]},
    ],
}
case("ip_conflict", "TOPO_IP_CONFLICT", _ip_conflict)


# ---------------------------------------------------------------- addressing 类
def _addressing_site(point: dict[str, Any]) -> dict[str, Any]:
    site = {
        "site": "pts",
        "nodes": {
            "host": {"kind": "host"},
            "plc": {"kind": "plc", "ports": {"eth0": {"role": "slave", "ip": "192.168.1.10"}}},
        },
        "links": [
            {"id": "eth", "a": "host", "b": "plc.eth0", "services": ["read"]},
        ],
        "addressing": [point],
    }
    return site


case(
    "missing_via",
    "TOPO_MISSING_VIA",
    _addressing_site(
        {
            "name": "p.novia",
            "route": ["plc.eth0"],
            "target": {"slave": 1, "func": 0x03, "addr": 0x0100, "count": 1},
        }
    ),
)

case(
    "mirror_without_max_age",
    "TOPO_BAD_MIRROR_AGE",
    _addressing_site(
        {
            "name": "p.stale",
            "via": "mirror",
            "plc_mirror": "%MW120",
            "route": ["plc.eth0"],
            "target": {"slave": 1, "func": 0x03, "addr": 0x0100, "count": 1},
        }
    ),
)

case(
    "bad_range",
    "TOPO_BAD_RANGE",
    _addressing_site(
        {
            "name": "p.range",
            "via": "direct",
            "target": {"slave": 1, "func": 0x06, "addr": 0x0020, "count": 1},
            "safe_range": {"min": 50, "max": 10},
        }
    ),
)

case(
    "bad_address",
    "TOPO_BAD_ADDRESS",
    _addressing_site(
        {
            "name": "p.addr",
            "via": "direct",
            "target": {"slave": 1, "func": 0x03, "addr": 0x1FFFF, "count": 1},
        }
    ),
)

case(
    "unreachable",
    "TOPO_UNREACHABLE",
    _addressing_site(
        {
            "name": "p.write",
            "via": "proxy",
            "access": "write",
            "route": ["plc.eth0"],
            "target": {"slave": 1, "func": 0x06, "addr": 0x0020, "count": 1},
        }
    ),
)


def run() -> dict[str, Any]:
    """跑完全部自检，返回结构化结果（供 `embsite selftest --json`）。"""
    checks: list[dict[str, Any]] = []

    # 1. 好样例必须零 issue
    good_issues = validate(build_site(GOOD_SITE))
    checks.append(
        {
            "name": "good_site_is_clean",
            "ok": not good_issues,
            "detail": [i.to_dict() for i in good_issues],
        }
    )

    # 2. 每个坏样例必须命中自己的错误码
    for name, expected, data in CASES:
        codes = {i.code for i in validate(build_site(data))}
        checks.append(
            {
                "name": f"bad_case.{name}",
                "ok": expected in codes,
                "detail": {"expected": expected, "got": sorted(codes)},
            }
        )

    # 3. 退出码表自身的一致性
    values = [int(e) for e in Exit]
    checks.append(
        {
            "name": "exit_codes_unique",
            "ok": len(values) == len(set(values)) and values == sorted(values),
            "detail": {"count": len(values)},
        }
    )

    # 4. 工具链解析的三种关键状态（不碰文件系统、不依赖 PATH）
    import sys

    from .toolchain import Toolchain, resolve

    plat = "win32" if sys.platform.startswith("win") else "linux"
    other_plat = "linux" if plat == "win32" else "win32"

    checks.append(
        {
            "name": "toolchain.declared",
            "ok": resolve(
                "python",
                [Toolchain(name="py", provides=("python",), executable=sys.executable)],
                plat,
            ).state
            == "declared",
            "detail": "声明了绝对路径 -> declared",
        }
    )
    checks.append(
        {
            "name": "toolchain.other_platform",
            "ok": resolve(
                "west",
                [Toolchain(name="z", provides=("west",), platform=(other_plat,))],
                plat,
            ).state
            == "other-platform",
            "detail": "别平台的条目不算缺失，不该建议重装",
        }
    )
    checks.append(
        {
            "name": "toolchain.missing",
            "ok": resolve("no-such-tool-embsite-selftest", [], plat).state == "missing",
            "detail": "既没声明也不在 PATH 上 -> missing",
        }
    )

    failed = [c for c in checks if not c["ok"]]
    return {
        "ok": not failed,
        "checks": checks,
        "passed": len(checks) - len(failed),
        "total": len(checks),
    }

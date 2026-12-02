"""现场图模型：Node / Port / Link / Endpoint（docs/ARCHITECTURE.md §5.1.2）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

NODE_KINDS = ("host", "probe", "mcu", "plc", "device", "gateway", "tap")
PORT_ROLES = ("master", "slave", "tap")

#: 端口上挂物理参数；这些键会被 validate 拿去和 Link 侧比对
LINK_PARAM_KEYS = ("baud", "parity", "stop", "data_bits")


@dataclass(frozen=True)
class Endpoint:
    """链路的一端。`port` 为 None 表示直接连在 Node 上（host 侧通常如此）。"""

    node: str
    port: str | None = None
    resolved: bool = True

    def __str__(self) -> str:
        return self.node if self.port is None else f"{self.node}.{self.port}"


@dataclass(frozen=True)
class Port:
    name: str
    node: str
    role: str | None
    params: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.node}.{self.name}"


@dataclass(frozen=True)
class Node:
    name: str
    kind: str
    ports: dict[str, Port] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Link:
    id: str
    a: Endpoint
    b: Endpoint
    physical: dict[str, Any] = field(default_factory=dict)
    protocol: dict[str, Any] = field(default_factory=dict)
    services: frozenset[str] = field(default_factory=frozenset)
    relay: dict[str, Any] | None = None

    @property
    def segment(self) -> str | None:
        """物理段标注（R-01）。总线是校验时的派生视图，不是存储概念。"""
        seg = self.physical.get("segment")
        return str(seg) if seg is not None else None

    def other(self, ep: Endpoint) -> Endpoint:
        return self.b if ep == self.a else self.a

    def touches(self, node: str) -> bool:
        return self.a.node == node or self.b.node == node


@dataclass
class Site:
    name: str
    nodes: dict[str, Node]
    links: list[Link]
    addressing: list[dict[str, Any]] = field(default_factory=list)
    addressing_defaults: dict[str, Any] = field(default_factory=dict)
    safety: dict[str, Any] = field(default_factory=dict)
    defaults: dict[str, Any] = field(default_factory=dict)
    #: R-05：所有被 include 的文件原文 {相对路径: 文本}，进 sites.snapshot
    sources: dict[str, str] = field(default_factory=dict)
    #: R-05：按解析后的配置图计算的摘要，不是主文件字节的摘要
    digest: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def port(self, node: str, port: str) -> Port | None:
        n = self.nodes.get(node)
        return n.ports.get(port) if n else None

    def host(self) -> Node | None:
        for n in self.nodes.values():
            if n.kind == "host":
                return n
        return None

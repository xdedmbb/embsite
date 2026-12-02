"""拓扑一致性检查（docs/ARCHITECTURE.md §5.1.5）。

每个检查返回 `TOPO_*` 错误码；CLI 把任一 issue 映射成退出码 35。
新增检查必须同时补一份坏 fixture（评审 W1 验收：10 份坏 yaml 表驱动）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .graph import find_path, link_between, segment_groups, service_ok
from .loader import _resolve_endpoint
from .model import LINK_PARAM_KEYS, NODE_KINDS, PORT_ROLES, Site

#: 4x 保持寄存器 / 线圈的地址上界（功能码 3/4/6/16 都用 16 位地址）
_ADDR_MAX = 0xFFFF


@dataclass(frozen=True)
class Issue:
    code: str
    where: str
    message: str
    hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"code": self.code, "where": self.where, "message": self.message}
        if self.hint:
            d["hint"] = self.hint
        return d


def validate(site: Site) -> list[Issue]:
    issues: list[Issue] = []
    issues += _check_nodes(site)
    issues += _check_endpoints(site)
    issues += _check_link_params(site)
    issues += _check_segments(site)
    issues += _check_ips(site)
    issues += _check_addressing(site)
    return issues


# ---------------------------------------------------------------- 链路物理参数
def _check_link_params(site: Site) -> Iterable[Issue]:
    """链路声明的物理参数必须与两端端口一致。

    这条是**链路级**的，与 segment 无关：即使一根线上只有一个从站，
    波特率写错也照样通不了。R-01 引入 segment 后不要去动它。
    """
    for link in site.links:
        for ep in (link.a, link.b):
            if ep.port is None or not ep.resolved:
                continue
            port = site.port(ep.node, ep.port)
            if port is None:
                continue
            for key in LINK_PARAM_KEYS:
                want, got = link.physical.get(key), port.params.get(key)
                if want is not None and got is not None and want != got:
                    yield Issue(
                        code="TOPO_PARAM_MISMATCH",
                        where=f"links.{link.id} ↔ {port.key}",
                        message=f"{key} 不一致：link={want!r} port={got!r}",
                    )


# ---------------------------------------------------------------- 节点与端口
def _check_nodes(site: Site) -> Iterable[Issue]:
    if site.host() is None:
        yield Issue(
            code="TOPO_NO_HOST",
            where="nodes",
            message="缺少 kind: host 的节点；所有命令都从 host 出发",
            hint="在 nodes 里加 { host: { kind: host } }",
        )

    for node in site.nodes.values():
        if node.kind not in NODE_KINDS:
            yield Issue(
                code="TOPO_BAD_NODE_KIND",
                where=f"nodes.{node.name}",
                message=f"未知 kind: {node.kind!r}，合法值 {NODE_KINDS}",
            )

    linked = {n for link in site.links for n in (link.a.node, link.b.node)}
    for name in site.nodes:
        if name not in linked:
            yield Issue(
                code="TOPO_ORPHAN_NODE",
                where=f"nodes.{name}",
                message=f"节点 {name!r} 没有连到任何链路",
                hint="补一条 link，或删掉这个节点",
            )


def _check_endpoints(site: Site) -> Iterable[Issue]:
    """R-02 的教训：端口可以声明了却没人接（孤儿端口），链路也可以指向不存在的端点。"""
    referenced: set[tuple[str, str | None]] = set()

    for link in site.links:
        for ep in (link.a, link.b):
            if not ep.resolved:
                yield Issue(
                    code="TOPO_UNKNOWN_ENDPOINT",
                    where=f"links.{link.id}",
                    message=f"端点 {ep.node!r} 不是已知节点",
                    hint="检查拼写，或先声明该节点",
                )
                continue
            referenced.add((ep.node, ep.port))
            if ep.port is not None:
                node = site.nodes[ep.node]
                if ep.port not in node.ports:
                    yield Issue(
                        code="TOPO_UNKNOWN_ENDPOINT",
                        where=f"links.{link.id}",
                        message=f"节点 {ep.node!r} 上没有声明端口 {ep.port!r}",
                        hint=f"已声明端口：{sorted(node.ports) or '(无)'}",
                    )

    for node in site.nodes.values():
        for port in node.ports.values():
            if (port.node, port.name) not in referenced:
                yield Issue(
                    code="TOPO_ORPHAN_PORT",
                    where=f"nodes.{node.name}.ports.{port.name}",
                    message=f"端口 {port.key!r} 声明了，但没有任何 link 接到它",
                    hint="补一条 link，或删掉这个端口",
                )
            if port.role is not None and port.role not in PORT_ROLES:
                yield Issue(
                    code="TOPO_BAD_PORT_ROLE",
                    where=f"nodes.{node.name}.ports.{port.name}",
                    message=f"未知 role: {port.role!r}，合法值 {PORT_ROLES}",
                )


# ---------------------------------------------------------------- 总线（segment）
def _check_segments(site: Site) -> Iterable[Issue]:
    for seg, links in segment_groups(site).items():
        masters: dict[str, str] = {}
        slave_ids: dict[Any, str] = {}

        for link in links:
            for ep in (link.a, link.b):
                if ep.port is None:
                    continue
                port = site.port(ep.node, ep.port)
                if port is None:
                    continue
                if port.role == "master":
                    masters[port.key] = link.id
                if port.role == "slave" and "slave_id" in port.params:
                    sid = port.params["slave_id"]
                    if sid in slave_ids:
                        yield Issue(
                            code="TOPO_DUPLICATE_SLAVE_ID",
                            where=f"segment:{seg}",
                            message=f"slave_id {sid!r} 在段 {seg!r} 上重复（{slave_ids[sid]} 与 {port.key}）",
                        )
                    slave_ids[sid] = port.key

        if len(masters) > 1:
            yield Issue(
                code="TOPO_DUAL_MASTER",
                where=f"segment:{seg}",
                message=f"段 {seg!r} 上出现 {len(masters)} 个 master：{sorted(masters)}",
                hint="RS485 同一时刻只能有一个主站；把其中一个改成 slave，或拆成两段",
            )


def _check_ips(site: Site) -> Iterable[Issue]:
    seen: dict[str, str] = {}
    for node in site.nodes.values():
        for port in node.ports.values():
            ip = port.params.get("ip")
            if not ip:
                continue
            if ip in seen:
                yield Issue(
                    code="TOPO_IP_CONFLICT",
                    where=f"{seen[ip]} ↔ {port.key}",
                    message=f"IP {ip} 被两个端口占用",
                )
            seen[ip] = port.key


# ---------------------------------------------------------------- addressing
def _hint(site: Site, ep: str):
    return _resolve_endpoint(list(site.nodes), ep)


def _route_pairs(site: Site, point: dict[str, Any]) -> list[tuple[object, object]]:
    """把 route 拆成连续端点对。

    `direct` 是设备侧发起、不经过 host 的写，所以不强制要求 host 可达；
    `mirror` / `proxy` 是 host 发起的，必须以 host 开头。
    """
    route = point.get("route") or []
    seq = (["host"] if point.get("via") in ("mirror", "proxy") else []) + [str(r) for r in route]
    eps = [_hint(site, s) for s in seq]
    return list(zip(eps, eps[1:]))


def _check_addressing(site: Site) -> Iterable[Issue]:
    seen_names: set[str] = set()

    for idx, point in enumerate(site.addressing):
        if not isinstance(point, dict):
            yield Issue(
                code="TOPO_BAD_ADDRESSING",
                where=f"addressing[{idx}]",
                message="addressing 条目必须是 mapping",
            )
            continue

        name = point.get("name") or f"#{idx}"
        where = f"addressing.{name}"
        if name in seen_names:
            yield Issue(code="TOPO_DUPLICATE_POINT", where=where, message="数据点重名")
        seen_names.add(str(name))

        # R-03：via 必填；mirror 必须有 max_age
        via = point.get("via")
        if via not in ("mirror", "proxy", "direct"):
            yield Issue(
                code="TOPO_MISSING_VIA",
                where=where,
                message=f"via 缺失或非法（{via!r}）；必须显式声明 mirror | proxy | direct",
                hint="缺省会让实现分叉，最终表现为『有时候读到旧值』",
            )
        elif via == "mirror":
            if point.get("mirror_max_age_ms") is None:
                yield Issue(
                    code="TOPO_BAD_MIRROR_AGE",
                    where=where,
                    message="via: mirror 必须声明 mirror_max_age_ms，否则无法判定镜像是否过期",
                )
            if not point.get("plc_mirror"):
                yield Issue(
                    code="TOPO_BAD_MIRROR_AGE",
                    where=where,
                    message="via: mirror 必须声明 plc_mirror（读哪一个镜像地址）",
                )

        # 地址范围
        target = point.get("target") or {}
        func = target.get("func", 0x03)
        addr = target.get("addr")
        if isinstance(addr, int) and not (0 <= addr <= _ADDR_MAX):
            yield Issue(
                code="TOPO_BAD_ADDRESS",
                where=where,
                message=f"addr 0x{addr:X} 超出功能码 {func} 的 16 位地址范围",
            )
        if isinstance(func, int) and func not in (0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x0F, 0x10):
            yield Issue(
                code="TOPO_BAD_ADDRESS",
                where=where,
                message=f"未知功能码 0x{func:X}",
            )

        # safe_range 语义
        sr = point.get("safe_range")
        if isinstance(sr, dict):
            lo, hi = sr.get("min"), sr.get("max")
            if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and lo > hi:
                yield Issue(
                    code="TOPO_BAD_RANGE",
                    where=where,
                    message=f"safe_range 语义错误：min={lo} > max={hi}",
                )

        # 路由可达性
        access = point.get("access", "read")
        service = "write" if access == "write" else "read"
        pairs = _route_pairs(site, point)
        for one, other in pairs:  # type: ignore[misc]
            if one.node == other.node:
                continue  # 节点内部转发（PLC 里 %MW120 ↔ 4x 偏移），不是链路上的一跳
            if not one.resolved or not other.resolved:
                yield Issue(
                    code="TOPO_UNKNOWN_ENDPOINT",
                    where=where,
                    message=f"route 里引用了未知端点：{one} → {other}",
                )
                continue
            link = link_between(site, one, other)  # type: ignore[arg-type]
            if link is None:
                yield Issue(
                    code="TOPO_UNREACHABLE",
                    where=where,
                    message=f"route 里 {one} → {other} 没有对应链路",
                    hint="补一条 link，或修正 route",
                )
            elif not service_ok(site, link, service):
                yield Issue(
                    code="TOPO_UNREACHABLE",
                    where=where,
                    message=f"链路 {link.id!r} 未声明 service {service!r}（现有 {sorted(link.services)}）",
                )

        # host 到目标是否真的可达（只对 host 发起的取数方式）
        if via in ("mirror", "proxy"):
            goal = str((point.get("route") or ["host"])[0])
            goal_node = _hint(site, goal).node
            if find_path(site, "host", goal_node, service) is None:
                yield Issue(
                    code="TOPO_UNREACHABLE",
                    where=where,
                    message=f"host 无法通过 {service!r} 到达 {goal_node}",
                )

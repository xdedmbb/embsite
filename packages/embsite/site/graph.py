"""可达性与路径搜索（docs/ARCHITECTURE.md §5.1.2 的核心算法）。

    available(service, from, to)
      = ∃ 一条路径 from → … → to，使路径上每一条 link 都满足 service ∈ link.services

总线是**派生视图**（R-01）：`segment_groups()` 把同 segment 的链路聚合起来，
只给 validate / 渲染用，不改变图本身仍是点对点这一事实。
"""

from __future__ import annotations

from collections import defaultdict, deque

from .model import Endpoint, Link, Site


def adjacency(site: Site) -> dict[str, list[tuple[Link, str]]]:
    """节点级邻接表：node -> [(link, 邻接节点)]。"""
    adj: dict[str, list[tuple[Link, str]]] = defaultdict(list)
    for link in site.links:
        if not (link.a.resolved and link.b.resolved):
            continue
        adj[link.a.node].append((link, link.b.node))
        adj[link.b.node].append((link, link.a.node))
    return adj


def service_ok(site: Site, link: Link, service: str) -> bool:
    """这一跳能否承载 `service`。

    规则与文档 §5.1.2 一致，另加一条实现时才暴露出来的例外：
    **host ↔ probe 是"物理接插"，不是"协议跳"，因此不做 service 求交。**

    理由：`flash` / `mem` / `rtt` 是**探针**的能力，不是那根 USB 线的能力。
    要求 USB 线声明 `[flash, reset]` 等于把物理接插误当成协议能力。

    边界要收得很紧——只豁免 probe，不能豁免所有 host 链路：
    `host ↔ plc.eth0` 本身就是 Modbus TCP 那一跳，`write` 必须在那里声明，
    否则"能不能写变频器"的求交就漏了一整层（这是第一版写错的地方）。
    """
    if service in link.services:
        return True
    kinds = set()
    for ep in (link.a, link.b):
        node = site.nodes.get(ep.node)
        if node is not None:
            kinds.add(node.kind)
    return "host" in kinds and "probe" in kinds


def find_path(site: Site, start: str, goal: str, service: str) -> list[Link] | None:
    """BFS 找一条每一跳都支持 `service` 的路径。返回 None 表示不可达。"""
    if start == goal:
        return []
    adj = adjacency(site)
    queue: deque[tuple[str, list[Link]]] = deque([(start, [])])
    seen = {start}
    while queue:
        node, path = queue.popleft()
        for link, nxt in adj.get(node, []):
            if not service_ok(site, link, service):
                continue
            if nxt == goal:
                return path + [link]
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + [link]))
    return None


def available(site: Site, service: str, start: str, goal: str) -> bool:
    return find_path(site, start, goal, service) is not None


def segment_groups(site: Site) -> dict[str, list[Link]]:
    """按 `physical.segment` 分组。没有 segment 的链路不进任何总线组。"""
    groups: dict[str, list[Link]] = defaultdict(list)
    for link in site.links:
        if link.segment:
            groups[link.segment].append(link)
    return groups


def link_between(site: Site, one: Endpoint, other: Endpoint) -> Link | None:
    """找直接连接这两个端点的链路（方向无关）。"""
    for link in site.links:
        if (link.a == one and link.b == other) or (link.a == other and link.b == one):
            return link
    return None


def path_display(path: list[Link], start: str) -> list[str]:
    """把链路序列渲染成节点序列，供 `topo path --json` 输出。"""
    nodes = [start]
    cur = start
    for link in path:
        nxt = link.b.node if link.a.node == cur else link.a.node
        nodes.append(nxt)
        cur = nxt
    return nodes

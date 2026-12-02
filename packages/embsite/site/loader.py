"""yaml/json -> Site，含 include 解析与 digest 计算（R-05）。

R-09 的兑现方式：
- `.json` 走标准库，零依赖；
- `.yaml` 优先用 PyYAML，没有就落到内置的**严格子集解析器**（`_yamlmini`），
  两者都不可用时才报错。也就是说：**只装 Python 也能读 .yaml 站点**，
  但用了锚点/块标量这类构造的站点会明确要求安装 PyYAML，而不是被猜着解析。
"""

from __future__ import annotations

import hashlib
import json
import pathlib
from typing import Any

from ..contract.errors import EmbsiteError
from ..contract.exits import Exit
from ._yamlmini import YamlSubsetError
from ._yamlmini import safe_load as _yaml_subset_load
from .model import Endpoint, Link, Node, Port, Site

YAML_SUFFIXES = {".yaml", ".yml"}
JSON_SUFFIXES = {".json"}


def yaml_backend() -> str:
    """当前用的是哪个 YAML 实现。doctor 与 build.begin 都要如实记录。"""
    try:
        import yaml  # noqa: F401, PLC0415

        return "pyyaml"
    except ImportError:
        return "yamlmini"


def _load_yaml_module():
    try:
        import yaml  # noqa: PLC0415  (可选依赖，故意延迟导入)
    except ImportError:
        return None
    return yaml


def parse_text(text: str, fmt: str) -> Any:
    if fmt == "json":
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise EmbsiteError(
                code="USAGE",
                message=f"JSON 解析失败：{exc}",
                exit_code=Exit.USAGE,
            ) from exc
    if fmt == "yaml":
        yaml = _load_yaml_module()
        if yaml is not None:
            try:
                return yaml.safe_load(text)
            except Exception as exc:  # noqa: BLE001 - PyYAML 的异常类型太杂
                raise EmbsiteError(
                    code="USAGE",
                    message=f"YAML 解析失败：{exc}",
                    exit_code=Exit.USAGE,
                ) from exc
        try:
            return _yaml_subset_load(text)
        except YamlSubsetError as exc:
            raise EmbsiteError(
                code="USAGE",
                message=f"YAML 子集解析失败：{exc}",
                hint="该站点用了内置解析器不支持的语法（锚点/块标量/多文档等）；"
                "安装 PyYAML 可获得完整支持：pip install 'embsite[yaml]'",
                exit_code=Exit.USAGE,
            ) from exc
    raise EmbsiteError(code="USAGE", message=f"不识别的格式：{fmt}")


def _fmt_of(path: pathlib.Path) -> str:
    suffix = path.suffix.lower()
    if suffix in YAML_SUFFIXES:
        return "yaml"
    if suffix in JSON_SUFFIXES:
        return "json"
    raise EmbsiteError(
        code="USAGE",
        message=f"站点文件后缀必须是 .yaml/.yml/.json，实际是 {path.suffix!r}",
        exit_code=Exit.USAGE,
    )


def read_site_file(path: pathlib.Path) -> Any:
    if not path.exists():
        raise EmbsiteError(
            code="USAGE",
            message=f"站点文件不存在：{path}",
            hint="embsite site list 可查看可用站点",
            exit_code=Exit.USAGE,
        )
    return parse_text(path.read_text(encoding="utf-8"), _fmt_of(path))


def _resolve_endpoint(node_names: list[str], raw: str) -> Endpoint:
    """`plc` -> Node 端点；`plc.eth0` -> Port 端点。

    用最长前缀匹配，避免节点名里本来就带点（如 `line3.mcu`）时被拆错。
    """
    for name in sorted(node_names, key=len, reverse=True):
        if raw == name:
            return Endpoint(node=name, port=None, resolved=True)
        if raw.startswith(name + "."):
            return Endpoint(node=name, port=raw[len(name) + 1 :], resolved=True)
    return Endpoint(node=raw, port=None, resolved=False)


def _collect_includes(
    data: dict[str, Any], base_dir: pathlib.Path, sources: dict[str, str], depth: int = 0
) -> list[dict[str, Any]]:
    """展开 include，把每个文件的原文记进 sources（R-05）。"""
    if depth > 8:
        raise EmbsiteError(code="USAGE", message="include 嵌套过深（>8），疑似循环引用")

    included_addressing: list[dict[str, Any]] = []
    for rel in data.get("include") or []:
        inc_path = (base_dir / str(rel)).resolve()
        text = inc_path.read_text(encoding="utf-8")
        key = str(rel)
        sources[key] = text
        inc_data = parse_text(text, _fmt_of(inc_path))

        if isinstance(inc_data, list):
            included_addressing.extend(inc_data)
            continue
        if not isinstance(inc_data, dict):
            raise EmbsiteError(
                code="USAGE", message=f"include 的 {rel} 既不是 mapping 也不是 list"
            )
        if "include" in inc_data:
            included_addressing.extend(
                _collect_includes(inc_data, inc_path.parent, sources, depth + 1)
            )
        included_addressing.extend(inc_data.get("addressing") or [])
        if inc_data.get("addressing_defaults"):
            data.setdefault("addressing_defaults", {}).update(inc_data["addressing_defaults"])
    return included_addressing


def build_site(data: dict[str, Any], *, sources: dict[str, str] | None = None) -> Site:
    """纯函数：dict -> Site。不碰文件系统，方便测试与未来的 jsonl 回放。"""
    if not isinstance(data, dict):
        raise EmbsiteError(code="USAGE", message="站点文件顶层必须是 mapping")

    name = data.get("site") or data.get("name")
    if not name:
        raise EmbsiteError(
            code="USAGE", message="站点文件缺少 `site:` 名称", exit_code=Exit.USAGE
        )

    raw_nodes = data.get("nodes") or {}
    if not isinstance(raw_nodes, dict):
        raise EmbsiteError(code="USAGE", message="`nodes:` 必须是 mapping")

    nodes: dict[str, Node] = {}
    for node_name, node_raw in raw_nodes.items():
        node_raw = node_raw or {}
        ports: dict[str, Port] = {}
        for port_name, port_raw in (node_raw.get("ports") or {}).items():
            port_raw = port_raw or {}
            params = {
                k: v
                for k, v in port_raw.items()
                if k not in ("role",)
            }
            ports[port_name] = Port(
                name=port_name,
                node=node_name,
                role=port_raw.get("role"),
                params=params,
            )
        nodes[node_name] = Node(
            name=node_name,
            kind=str(node_raw.get("kind", "device")),
            ports=ports,
            raw=node_raw,
        )

    node_names = list(nodes)
    links: list[Link] = []
    for idx, link_raw in enumerate(data.get("links") or []):
        if not isinstance(link_raw, dict):
            raise EmbsiteError(code="USAGE", message=f"links[{idx}] 必须是 mapping")
        lid = link_raw.get("id") or f"link{idx}"
        a_raw, b_raw = link_raw.get("a"), link_raw.get("b")
        if not a_raw or not b_raw:
            raise EmbsiteError(
                code="USAGE", message=f"link {lid!r} 缺少 a/b 端点"
            )
        links.append(
            Link(
                id=str(lid),
                a=_resolve_endpoint(node_names, str(a_raw)),
                b=_resolve_endpoint(node_names, str(b_raw)),
                physical=dict(link_raw.get("physical") or {}),
                protocol=dict(link_raw.get("protocol") or {}),
                services=frozenset(link_raw.get("services") or []),
                relay=link_raw.get("relay"),
            )
        )

    site = Site(
        name=str(name),
        nodes=nodes,
        links=links,
        addressing=list(data.get("addressing") or []),
        addressing_defaults=dict(data.get("addressing_defaults") or {}),
        safety=dict(data.get("safety") or {}),
        defaults=dict(data.get("defaults") or {}),
        sources=dict(sources or {}),
        raw=data,
    )

    # R-05：digest 覆盖"解析后的配置图"（含 include 进来的内容），不是主文件字节
    canonical = {
        "site": site.name,
        "nodes": {n: site.nodes[n].raw for n in sorted(site.nodes)},
        "links": [
            {
                "id": l.id,
                "a": str(l.a),
                "b": str(l.b),
                "physical": l.physical,
                "services": sorted(l.services),
            }
            for l in site.links
        ],
        "addressing": site.addressing,
        "addressing_defaults": site.addressing_defaults,
        "safety": site.safety,
    }
    blob = json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    site.digest = "sha256:" + hashlib.sha256(blob).hexdigest()
    return site


def load_site(path: str | pathlib.Path) -> Site:
    """从磁盘加载站点，展开 include，返回带 digest 的 Site。"""
    p = pathlib.Path(path)
    data = read_site_file(p)
    if not isinstance(data, dict):
        raise EmbsiteError(code="USAGE", message="站点文件顶层必须是 mapping")
    sources: dict[str, str] = {p.name: p.read_text(encoding="utf-8")}
    included = _collect_includes(data, p.parent, sources)
    if included:
        data = dict(data)
        data["addressing"] = list(data.get("addressing") or []) + included
    return build_site(data, sources=sources)

"""命令行入口 —— 只做"参数 → service 调用 → 外壳"的转译，不放业务逻辑。

纪律（§3）：每个命令都有 `--json`；人类可读输出是二等的；
退出码与 error.code 是公开 API。
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from typing import Any, Callable

from . import CONTRACT_VERSION, __version__, selftest as selftest_mod
from .contract.errors import EmbsiteError, envelope
from .contract.exits import EXIT_FOR_TOPO, Exit
from .site.graph import find_path, path_display, segment_groups
from .site.loader import load_site
from .site.validate import validate


def _force_utf8() -> None:
    """R-24：显式 UTF-8 输出，不依赖控制台代码页，不写 BOM。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", newline="\n")  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001 - 非 TTY / 已替换的流
            pass


def _emit(payload: dict[str, Any], as_json: bool, human: Callable[[dict[str, Any]], None]) -> None:
    if as_json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    else:
        human(payload)


# ---------------------------------------------------------------- doctor
def _tool_state(name: str) -> dict[str, str]:
    """单态探测：只报"在不在 PATH 上"。

    R-31 的三态（on-path / declared / missing）要等 bench.lock 落地，
    这里先不假装有，免得给错建议。
    """
    from shutil import which

    path = which(name)
    return {"tool": name, "state": "on-path" if path else "missing", "path": path or ""}


def cmd_doctor(args: argparse.Namespace) -> int:
    from .site.loader import yaml_backend

    backend = yaml_backend()
    yaml_state = {
        "tool": "yaml",
        "state": "on-path" if backend == "pyyaml" else "declared",
        "path": "PyYAML" if backend == "pyyaml" else "内置严格子集解析器（零依赖；锚点/块标量会要求安装 PyYAML）",
    }

    result = {
        "embsite": __version__,
        "contract": CONTRACT_VERSION,
        "python": platform.python_version(),
        "platform": platform.system(),
        "checks": [
            {
                "tool": "python",
                "state": "on-path" if sys.version_info >= (3, 11) else "missing",
                "path": sys.executable,
            },
            yaml_state,
            _tool_state("west"),
            _tool_state("openocd"),
        ],
        "toolchains": {"state": "not-configured", "note": "R-31：bench.lock 尚未实现"},
    }
    ok = all(c["state"] in ("on-path", "declared") for c in result["checks"] if c["tool"] == "python")

    def human(env: dict[str, Any]) -> None:
        r = env["result"]
        print(f"embsite {r['embsite']}  contract v{r['contract']}")
        print(f"python  {r['python']}  {r['platform']}")
        for c in r["checks"]:
            mark = {"on-path": "ok", "declared": "declared", "missing": "missing"}[c["state"]]
            print(f"  {mark:9} {c['tool']:10} {c['path']}")

    _emit(envelope("doctor", ok=ok, result=result), args.json, human)
    return int(Exit.OK if ok else Exit.TOOL_MISSING)


# ---------------------------------------------------------------- selftest
def cmd_selftest(args: argparse.Namespace) -> int:
    report = selftest_mod.run()

    def human(env: dict[str, Any]) -> None:
        r = env["result"]
        for c in r["checks"]:
            print(f"  {'PASS' if c['ok'] else 'FAIL'}  {c['name']}")
            if not c["ok"]:
                print(f"        {json.dumps(c['detail'], ensure_ascii=False)}")
        print(f"\n{r['passed']}/{r['total']} 项通过")

    _emit(envelope("selftest", ok=report["ok"], result=report), args.json, human)
    return int(Exit.OK if report["ok"] else Exit.ASSERT_FAILED)


# ---------------------------------------------------------------- site
def cmd_site_validate(args: argparse.Namespace) -> int:
    site = load_site(args.path)
    issues = validate(site)
    result = {
        "site": site.name,
        "digest": site.digest,
        "sources": sorted(site.sources),
        "nodes": len(site.nodes),
        "links": len(site.links),
        "segments": {k: len(v) for k, v in segment_groups(site).items()},
        "issues": [i.to_dict() for i in issues],
    }

    def human(env: dict[str, Any]) -> None:
        r = env["result"]
        print(f"site {r['site']}  {r['digest'][:19]}…  nodes={r['nodes']} links={r['links']}")
        if r["segments"]:
            print(f"  segments: {r['segments']}")
        if not r["issues"]:
            print("  ok  没有发现问题")
        for i in r["issues"]:
            print(f"  ✗ {i['code']}  {i['where']}")
            print(f"      {i['message']}")
            if i.get("hint"):
                print(f"      hint: {i['hint']}")

    ok = not issues
    _emit(envelope("site.validate", ok=ok, result=result), args.json, human)
    return int(Exit.OK if ok else EXIT_FOR_TOPO)


def cmd_site_show(args: argparse.Namespace) -> int:
    site = load_site(args.path)
    result = {
        "site": site.name,
        "digest": site.digest,
        "nodes": {
            n.name: {"kind": n.kind, "ports": {p.name: {"role": p.role} for p in n.ports.values()}}
            for n in site.nodes.values()
        },
        "links": [
            {"id": l.id, "a": str(l.a), "b": str(l.b), "segment": l.segment, "services": sorted(l.services)}
            for l in site.links
        ],
        "addressing": [p.get("name") for p in site.addressing],
    }

    def human(env: dict[str, Any]) -> None:
        r = env["result"]
        print(f"site {r['site']}")
        for name, n in r["nodes"].items():
            ports = ", ".join(f"{k}({v['role']})" for k, v in n["ports"].items()) or "-"
            print(f"  {name:8} {n['kind']:7} ports: {ports}")
        for l in r["links"]:
            seg = f" segment={l['segment']}" if l["segment"] else ""
            print(f"  {l['id']:12} {l['a']} <-> {l['b']}{seg}  services={l['services']}")

    _emit(envelope("site.show", ok=True, result=result), args.json, human)
    return int(Exit.OK)


# ---------------------------------------------------------------- topo
def cmd_topo_path(args: argparse.Namespace) -> int:
    site = load_site(args.site)
    path = find_path(site, args.from_node, args.to, args.service)

    if path is None:
        err = EmbsiteError(
            code="TOPO_UNREACHABLE",
            message=f"service {args.service!r} 无法从 {args.from_node!r} 到达 {args.to!r}",
            hint=f"embsite site show {args.site} 看拓扑；embsite site validate 查一致性",
            exit_code=EXIT_FOR_TOPO,
        )
        _emit(
            envelope("topo.path", ok=False, error=err),
            args.json,
            lambda env: print(f"{env['error']['code']}: {env['error']['message']}\n  hint: {env['error']['hint']}"),
        )
        return int(err.exit_code)

    result = {
        "service": args.service,
        "nodes": path_display(path, args.from_node),
        "links": [l.id for l in path],
        "hops": len(path),
    }

    def human(env: dict[str, Any]) -> None:
        r = env["result"]
        print(f"{r['service']}: {' → '.join(r['nodes'])}   ({r['hops']} 跳)")

    _emit(envelope("topo.path", ok=True, result=result), args.json, human)
    return int(Exit.OK)


# ---------------------------------------------------------------- 装配
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="embsite", description="Agent-agnostic embedded site toolkit")
    p.add_argument("--version", action="version", version=f"embsite {__version__} (contract v{CONTRACT_VERSION})")
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("doctor", help="诊断本机环境")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=cmd_doctor)

    s = sub.add_parser("selftest", help="无硬件自检")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_selftest)

    site_p = sub.add_parser("site", help="现场图操作")
    site_sub = site_p.add_subparsers(dest="site_command", required=True)

    v = site_sub.add_parser("validate", help="校验拓扑一致性")
    v.add_argument("path")
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=cmd_site_validate)

    sh = site_sub.add_parser("show", help="人类可读地展示现场图")
    sh.add_argument("path")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(func=cmd_site_show)

    topo = sub.add_parser("topo", help="拓扑派生能力")
    topo_sub = topo.add_subparsers(dest="topo_command", required=True)
    tp = topo_sub.add_parser("path", help="求一条支持该 service 的路径")
    tp.add_argument("--site", required=True)
    tp.add_argument("--from", dest="from_node", default="host")
    tp.add_argument("--to", required=True)
    tp.add_argument("--service", required=True)
    tp.add_argument("--json", action="store_true")
    tp.set_defaults(func=cmd_topo_path)

    return p


def main(argv: list[str] | None = None) -> int:
    _force_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except EmbsiteError as exc:
        _emit(
            envelope(getattr(args, "command", "unknown"), ok=False, error=exc),
            getattr(args, "json", False),
            lambda env: print(str(exc)),
        )
        return int(exc.exit_code)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

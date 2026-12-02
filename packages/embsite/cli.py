"""命令行入口 —— 只做"参数 → service 调用 → 外壳"的转译，不放业务逻辑。

纪律（§3）：每个命令都有 `--json`；人类可读输出是二等的；
退出码与 error.code 是公开 API。
"""

from __future__ import annotations

import argparse
import json
import pathlib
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


# ---------------------------------------------------------------- doctor / tool
def _resolve_lock(args: argparse.Namespace):
    from . import toolchain as tcm

    explicit = getattr(args, "lock", None)
    if explicit:
        p = pathlib.Path(explicit)
        return p, tcm.load_lock(p)
    found = tcm.discover_lock()
    if found is None:
        return None, []
    return found, tcm.load_lock(found)


def _probe_all(args: argparse.Namespace):
    """只探测 lock 里声明过的东西。

    刻意不硬编码"常见工具清单"：embsite 不替任何人决定该装什么，
    声明了就算数，没声明就不查（否则会在没装 Keil 的机器上永远报红）。
    """
    from . import toolchain as tcm

    lock_path, tcs = _resolve_lock(args)
    plat = tcm.current_platform()
    return lock_path, tcs, plat, tcm.resolve_all(tcm.declared_tools(tcs), tcs, plat)


def cmd_doctor(args: argparse.Namespace) -> int:
    from . import toolchain as tcm
    from .site.loader import yaml_backend

    lock_path, tcs, plat, resolutions = _probe_all(args)
    backend = yaml_backend()

    checks: list[dict[str, Any]] = [
        {
            "tool": "python",
            "state": "on-path" if sys.version_info >= (3, 11) else "missing",
            "path": sys.executable,
        },
        {
            "tool": "yaml",
            "state": "on-path" if backend == "pyyaml" else "declared",
            "path": "PyYAML" if backend == "pyyaml" else "内置严格子集解析器（零依赖）",
        },
    ]
    for r in resolutions:
        entry = r.to_dict()
        if r.state == "missing":
            plan = tcm.install_plan(r.tool, plat)
            if plan:
                entry["plan"] = plan
        checks.append(entry)

    counts: dict[str, int] = {}
    for c in checks:
        counts[c["state"]] = counts.get(c["state"], 0) + 1
    # stale 与 missing 都表示"用不了"：前者是声明过期，后者是真没装
    broken = [c["tool"] for c in checks if c["state"] in ("missing", "stale")]

    result = {
        "embsite": __version__,
        "contract": CONTRACT_VERSION,
        "python_version": platform.python_version(),
        "platform": plat,
        "lock": str(lock_path) if lock_path else None,
        "yaml_backend": backend,
        "checks": checks,
        "counts": counts,
        "broken": broken,
    }
    ok = not broken

    def human(env: dict[str, Any]) -> None:
        r = env["result"]
        print(f"embsite {r['embsite']}  contract v{r['contract']}  platform={r['platform']}")
        print(f"lock: {r['lock'] or '（未找到 lock：只检查 embsite 自身，不猜你装了什么）'}")
        for c in r["checks"]:
            tc = f"  [{c['toolchain']}]" if c.get("toolchain") else ""
            print(f"  {c['state']:14} {c['tool']:22} {c.get('path') or '-'}{tc}")
            if c.get("note"):
                print(f"                 {c['note']}")
            for cmd in c.get("plan") or []:
                print(f"                 plan: {cmd}")
        if r["broken"]:
            print(f"\n不可用 {len(r['broken'])} 项：{', '.join(r['broken'])}")
        else:
            print("\n全部可用")

    _emit(envelope("doctor", ok=ok, result=result), args.json, human)
    return int(Exit.OK if ok else Exit.TOOL_MISSING)


def cmd_tool_list(args: argparse.Namespace) -> int:
    lock_path, tcs, plat, resolutions = _probe_all(args)
    result = {
        "platform": plat,
        "lock": str(lock_path) if lock_path else None,
        "toolchains": [
            {
                "name": tc.name,
                "provides": list(tc.provides),
                "platform": list(tc.platform) if tc.platform else None,
                "version": tc.version,
                "executable": tc.executable,
                "venv": tc.venv,
                "activate": tc.activate,
            }
            for tc in tcs
        ],
        "resolved": [r.to_dict() for r in resolutions],
    }

    def human(env: dict[str, Any]) -> None:
        r = env["result"]
        print(f"lock: {r['lock'] or '（未找到）'}   platform={r['platform']}")
        for tc in r["toolchains"]:
            where = tc["executable"] or tc["venv"] or tc["activate"] or "-"
            plat_tag = ",".join(tc["platform"]) if tc["platform"] else "any"
            print(f"  {tc['name']:16} provides={tc['provides']} platform={plat_tag}")
            print(f"    {where}")
        for res in r["resolved"]:
            print(f"  {res['state']:14} {res['tool']:22} {res.get('path') or '-'}")

    _emit(envelope("tool.list", ok=True, result=result), args.json, human)
    return int(Exit.OK)


def cmd_tool_env(args: argparse.Namespace) -> int:
    """打印这个工具需要的 PATH/env，以及调用前缀。

    这是"agent 非交互也能用重工具链"的出口：
    适配器拿 argv_prefix + path 直接 subprocess，不必 source 任何 shell 配置。
    """
    from . import toolchain as tcm

    _, tcs = _resolve_lock(args)
    r = tcm.resolve(args.tool, tcs)
    result = {
        "tool": r.tool,
        "state": r.state,
        "path": r.path,
        "toolchain": r.toolchain,
        "argv_prefix": list(r.argv_prefix),
        "env": r.env,
        "note": r.note,
    }
    ok = r.state in ("on-path", "declared", "other-platform")

    def human(env: dict[str, Any]) -> None:
        rr = env["result"]
        print(f"{rr['tool']}: {rr['state']}  {rr.get('path') or ''}".rstrip())
        if rr.get("note"):
            print(f"  note: {rr['note']}")
        for k, v in rr["env"].items():
            print(f"  export {k}={v}")
        if rr["argv_prefix"]:
            print("  argv prefix: " + " ".join(rr["argv_prefix"]))

    _emit(envelope("tool.env", ok=ok, result=result), args.json, human)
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

    d = sub.add_parser("doctor", help="诊断本机环境（含工具链解析）")
    d.add_argument("--json", action="store_true")
    d.add_argument("--lock", help="显式指定 embsite.lock.yaml；默认从当前目录自动发现")
    d.set_defaults(func=cmd_doctor)

    tool_p = sub.add_parser("tool", help="工具链解析（只给路径，不代装）")
    tool_sub = tool_p.add_subparsers(dest="tool_command", required=True)

    tl = tool_sub.add_parser("list", help="列出 lock 里声明的工具链及解析结果")
    tl.add_argument("--json", action="store_true")
    tl.add_argument("--lock")
    tl.set_defaults(func=cmd_tool_list)

    te = tool_sub.add_parser("env", help="打印某个工具需要的 PATH/env 与调用前缀")
    te.add_argument("tool")
    te.add_argument("--json", action="store_true")
    te.add_argument("--lock")
    te.set_defaults(func=cmd_tool_env)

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

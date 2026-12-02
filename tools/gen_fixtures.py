"""从 selftest.CASES 生成 fixtures/bad/*.yaml 与 fixtures/good/minimal.yaml。

为什么要生成而不是手写：fixture 必须与自检用例**同源**，否则两边会漂。
这个小 dumper 只支持子集（mapping / list / 标量），故意不支持锚点与多行
—— 本站点的 schema 不需要它们，而"支持一半"比"明确不支持"更危险。
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "packages"))

from embsite import selftest  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SIMPLE_KEY = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")


def _scalar(v) -> str:
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if s and all(ch in SIMPLE_KEY for ch in s) and s not in ("true", "false", "null", "yes", "no"):
        return s
    return json.dumps(s, ensure_ascii=False)


def _emitter(obj, indent: int, out: list[str]) -> None:
    pad = "  " * indent
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = k if (k and all(ch in SIMPLE_KEY for ch in k)) else json.dumps(k, ensure_ascii=False)
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{key}:")
                _emitter(v, indent + 1, out)
            elif isinstance(v, (dict, list)):
                out.append(f"{pad}{key}: {'{}' if isinstance(v, dict) else '[]'}")
            else:
                out.append(f"{pad}{key}: {_scalar(v)}")
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict) and item:
                first = True
                for k, v in item.items():
                    key = k if (k and all(ch in SIMPLE_KEY for ch in k)) else json.dumps(k, ensure_ascii=False)
                    prefix = f"{pad}- " if first else f"{pad}  "
                    if isinstance(v, (dict, list)) and v:
                        out.append(f"{prefix}{key}:")
                        _emitter(v, indent + 2, out)
                    elif isinstance(v, (dict, list)):
                        out.append(f"{prefix}{key}: {'{}' if isinstance(v, dict) else '[]'}")
                    else:
                        out.append(f"{prefix}{key}: {_scalar(v)}")
                    first = False
            else:
                out.append(f"{pad}- {_scalar(item)}")
    else:  # pragma: no cover
        out.append(f"{pad}{_scalar(obj)}")


def dump_yaml(obj) -> str:
    out: list[str] = []
    _emitter(obj, 0, out)
    return "\n".join(out) + "\n"


def main() -> int:
    bad_dir = ROOT / "fixtures" / "bad"
    good_dir = ROOT / "fixtures" / "good"
    bad_dir.mkdir(parents=True, exist_ok=True)
    good_dir.mkdir(parents=True, exist_ok=True)

    for stale in bad_dir.glob("*.yaml"):
        stale.unlink()

    (good_dir / "minimal.yaml").write_text(dump_yaml(selftest.GOOD_SITE), encoding="utf-8", newline="\n")
    print(f"  fixtures/good/minimal.yaml")

    for name, expected, data in selftest.CASES:
        path = bad_dir / f"{name}.yaml"
        header = f"# 期望错误码：{expected}\n# 由 _gen_fixtures.py 从 embsite.selftest.CASES 生成，请勿手改\n"
        path.write_text(header + dump_yaml(data), encoding="utf-8", newline="\n")
        print(f"  fixtures/bad/{name}.yaml  ({expected})")

    print(f"\n共 {len(selftest.CASES)} 份坏 fixture + 1 份好 fixture")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

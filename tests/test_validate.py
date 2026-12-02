"""拓扑校验的表驱动测试。

三层覆盖：
1. 内存 dict（等价于评审 W1 验收的"10 份坏 yaml"，但零依赖）
2. 落盘 JSON（走 loader 的真实文件路径）
3. 落盘 YAML（fixtures/bad/*.yaml，仅当 PyYAML 可用时）
"""

from __future__ import annotations

import json

import pytest

from embsite import selftest
from embsite.site.loader import build_site, load_site
from embsite.site.validate import validate


def _codes(data: dict) -> set[str]:
    return {i.code for i in validate(build_site(data))}


def test_good_site_is_clean() -> None:
    assert validate(build_site(selftest.GOOD_SITE)) == []


@pytest.mark.parametrize("name,expected,data", selftest.CASES, ids=[c[0] for c in selftest.CASES])
def test_bad_case_hits_expected_code(name: str, expected: str, data: dict) -> None:
    assert expected in _codes(data), f"{name} 未命中 {expected}"


def test_at_least_ten_bad_cases() -> None:
    """评审 W1 验收：至少 10 份坏样例。"""
    assert len(selftest.CASES) >= 10


def test_load_json_file(tmp_path) -> None:
    p = tmp_path / "site.json"
    p.write_text(json.dumps(selftest.GOOD_SITE), encoding="utf-8")
    site = load_site(p)
    assert site.name == "minimal"
    assert site.digest.startswith("sha256:")
    assert validate(site) == []


yaml = pytest.importorskip("yaml", reason="PyYAML 不可用：跳过 yaml fixture 轮次")


@pytest.mark.parametrize("path", sorted((__import__("pathlib").Path(__file__).parent.parent / "fixtures" / "bad").glob("*.yaml")), ids=lambda p: p.stem)
def test_bad_yaml_fixtures(path) -> None:
    expected = path.read_text(encoding="utf-8").splitlines()[0].split("：", 1)[1].strip()
    codes = {i.code for i in validate(load_site(path))}
    assert expected in codes, f"{path.name}: 期望 {expected}，实际 {sorted(codes)}"


def test_good_yaml_fixture() -> None:
    import pathlib

    path = pathlib.Path(__file__).parent.parent / "fixtures" / "good" / "minimal.yaml"
    assert validate(load_site(path)) == []

"""内置 YAML 子集解析器与 PyYAML 的等价性测试。

这是 `_yamlmini` 的安全网：两套实现必须对同一份站点文件产出**完全相同**的结构。
没有 PyYAML 的环境会跳过（此时只跑 yamlmini 自己的单测）。
"""

from __future__ import annotations

import pathlib

import pytest

yaml = pytest.importorskip("yaml", reason="PyYAML 不可用，跳过等价性对照")

from embsite.site._yamlmini import safe_load as mini_load  # noqa: E402

ALL_YAML = sorted(pathlib.Path(__file__).parent.parent.glob("fixtures/**/*.yaml"))


def test_fixtures_exist() -> None:
    assert len(ALL_YAML) >= 10


@pytest.mark.parametrize("path", ALL_YAML, ids=lambda p: p.stem)
def test_mini_matches_pyyaml(path: pathlib.Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert mini_load(text) == yaml.safe_load(text), f"{path.name}: 两个解析器结果不一致"

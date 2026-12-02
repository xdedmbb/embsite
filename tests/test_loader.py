"""loader 层测试：include/digest（R-05）、内置 YAML 子集解析器。"""

from __future__ import annotations

import pathlib
import shutil

import pytest

from embsite.contract.errors import EmbsiteError
from embsite.site._yamlmini import YamlSubsetError, safe_load
from embsite.site.loader import load_site, yaml_backend
from embsite.site.validate import validate

FIXTURES = pathlib.Path(__file__).parent.parent / "fixtures"


def test_doc_example_is_valid() -> None:
    """R-02：文档 §5.1.6 的 line3 示例必须自洽通过。"""
    site = load_site(FIXTURES / "good" / "line3.yaml")
    assert site.name == "line3"
    assert validate(site) == [], [i.code for i in validate(site)]


def test_include_is_resolved_and_recorded() -> None:
    """R-05：include 进来的内容要进 addressing，且原文要进 sources（供 snapshot）。"""
    site = load_site(FIXTURES / "good" / "include" / "site.yaml")
    assert [p["name"] for p in site.addressing] == ["vfd.freq"]
    assert set(site.sources) == {"site.yaml", "addressing/vfd.yaml"}
    assert validate(site) == []


def test_digest_covers_included_file(tmp_path) -> None:
    """R-05 的核心：digest 必须覆盖解析后的配置图，而不是主文件字节。"""
    src = FIXTURES / "good" / "include"
    dst = tmp_path / "include"
    shutil.copytree(src, dst)

    before = load_site(dst / "site.yaml").digest

    # 只改被 include 的文件，主文件一字不动
    inc = dst / "addressing" / "vfd.yaml"
    inc.write_text(inc.read_text(encoding="utf-8").replace("scale: 0.01", "scale: 0.1"), encoding="utf-8")

    after = load_site(dst / "site.yaml").digest
    assert before != after, "改了 include 的内容但 digest 没变 —— snapshot 会丢证据"


def test_missing_file_raises() -> None:
    with pytest.raises(EmbsiteError):
        load_site(FIXTURES / "good" / "nope.yaml")


# ---------------------------------------------------------------- YAML 子集
def test_mini_parser_flow_and_nesting() -> None:
    text = """
# 注释
site: demo
nodes:
  host: { kind: host }
  mcu:
    kind: mcu
    ports:
      swd: { role: slave }
links:
  - id: swd
    a: host
    b: mcu.swd
    services: [flash, reset]
    physical: { transport: swd, speed: 4000 }
"""
    data = safe_load(text)
    assert data["site"] == "demo"
    assert data["nodes"]["host"] == {"kind": "host"}
    assert data["nodes"]["mcu"]["ports"]["swd"] == {"role": "slave"}
    assert data["links"][0]["services"] == ["flash", "reset"]
    assert data["links"][0]["physical"]["speed"] == 4000


def test_mini_parser_scalars() -> None:
    data = safe_load('a: 0x0100\nb: 1.5\nc: true\nd: null\ne: "x: y"\nf: \'p q\'\ng: plain text\n')
    assert data == {"a": 0x0100, "b": 1.5, "c": True, "d": None, "e": "x: y", "f": "p q", "g": "plain text"}


@pytest.mark.parametrize("bad", ["a: &anchor 1", "a: !tag 1", "a: |\n  text", "---\nb: 1"])
def test_mini_parser_rejects_unsupported(bad: str) -> None:
    """宁可报错不可猜：不支持就抛，不搞"尽力解释"。"""
    with pytest.raises(YamlSubsetError):
        safe_load(bad)


def test_backend_is_known() -> None:
    assert yaml_backend() in ("pyyaml", "yamlmini")

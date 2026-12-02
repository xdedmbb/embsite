"""严格 YAML 子集解析器 —— 标准库实现，作为 PyYAML 缺失时的兜底。

为什么需要它：R-09 要求"只装 Python 就能跑 selftest 与 validate"，
而评审 W1 的验收又是 `embsite site validate fixtures/bad/dual_master.yaml`。
若 .yaml 必须依赖 pip 包，这两条只能二选一。

**设计原则：宁可报错，不可猜。**
不支持的构造直接抛 YamlSubsetError（带行号），绝不"尽力解释"——
半吊子解析器最大的危险是把错的东西解析成对的。

支持：
  - `#` 注释、空行
  - 缩进块映射 / 块序列（含 `- key: value` 形式的列表项）
  - 单行 flow：`{a: 1, b: [x, y]}`
  - 标量：十进制/十六进制整数、浮点、true/false/null、单双引号字符串、plain 字符串

不支持（明确报错）：锚点 `&`/别名 `*`、标签 `!`、块标量 `|`/`>`、
多文档 `---`/`...`、合并键 `<<`、多行 flow。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_INT_DEC = re.compile(r"^[-+]?\d+$")
_INT_HEX = re.compile(r"^[-+]?0x[0-9a-fA-F]+$")
_FLOAT = re.compile(r"^[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?$")
_UNSUPPORTED_LEAD = ("&", "*", "!", "|", ">", "<<", "---", "...")

_TRUE = {"true", "yes", "on"}
_FALSE = {"false", "no", "off"}
_NULL = {"null", "~", ""}


class YamlSubsetError(ValueError):
    """子集之外的语法。带行号，方便直接指给用户看。"""

    def __init__(self, line_no: int, message: str) -> None:
        super().__init__(f"第 {line_no} 行：{message}")
        self.line_no = line_no


@dataclass
class _Line:
    no: int
    indent: int
    text: str


def _strip_comment(raw: str) -> str:
    """去掉行尾注释，注意别把引号里的 # 当注释。"""
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(raw):
        ch = raw[i]
        if quote:
            out.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(raw):
                out.append(raw[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            out.append(ch)
        elif ch == "#" and (not out or out[-1].isspace()):
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out).rstrip()


def _split_top_level(text: str, sep: str = ",") -> list[str]:
    """按顶层分隔符切分，尊重引号与嵌套括号。"""
    parts: list[str] = []
    depth = 0
    quote: str | None = None
    cur: list[str] = []
    for ch in text:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            cur.append(ch)
        elif ch in "[{":
            depth += 1
            cur.append(ch)
        elif ch in "]}":
            depth -= 1
            cur.append(ch)
        elif ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip() or parts:
        parts.append("".join(cur))
    return parts


def _split_key(text: str) -> tuple[str, str] | None:
    """把 `key: value` 切成两半；不是映射行则返回 None。"""
    quote: str | None = None
    depth = 0
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == ":" and depth == 0:
            rest = text[i + 1 :]
            if rest == "" or rest[0] in " \t":
                return text[:i].strip(), rest.strip()
    return None


def _parse_scalar(text: str, line_no: int) -> Any:
    text = text.strip()
    if text.startswith("{"):
        if not text.endswith("}"):
            raise YamlSubsetError(line_no, "flow mapping 必须在同一行内闭合")
        inner = text[1:-1].strip()
        if not inner:
            return {}
        result: dict[str, Any] = {}
        for chunk in _split_top_level(inner):
            pair = _split_key(chunk.strip())
            if pair is None:
                raise YamlSubsetError(line_no, f"flow mapping 里的 {chunk!r} 不是 key: value")
            k, v = pair
            result[str(_parse_scalar(k, line_no))] = _parse_scalar(v, line_no) if v else None
        return result
    if text.startswith("["):
        if not text.endswith("]"):
            raise YamlSubsetError(line_no, "flow sequence 必须在同一行内闭合")
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(c.strip(), line_no) for c in _split_top_level(inner)]
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        body = text[1:-1]
        if text[0] == "'":
            return body.replace("''", "'")
        return (
            body.replace("\\n", "\n")
            .replace("\\t", "\t")
            .replace('\\"', '"')
            .replace("\\\\", "\\")
        )
    low = text.lower()
    if low in _NULL:
        return None
    if low in _TRUE:
        return True
    if low in _FALSE:
        return False
    if _INT_HEX.match(text):
        return int(text, 16)
    if _INT_DEC.match(text):
        return int(text)
    if _FLOAT.match(text):
        return float(text)
    return text


def _parse_block(lines: list[_Line], i: int, indent: int) -> tuple[Any, int]:
    if i >= len(lines):
        return None, i
    if lines[i].text.lstrip().startswith("-"):
        return _parse_sequence(lines, i, indent)
    return _parse_mapping(lines, i, indent)


def _parse_mapping(lines: list[_Line], i: int, indent: int) -> tuple[dict[str, Any], int]:
    result: dict[str, Any] = {}
    while i < len(lines):
        line = lines[i]
        if line.indent < indent:
            break
        if line.indent > indent:
            raise YamlSubsetError(line.no, f"缩进不一致（期望 {indent}，实际 {line.indent}）")
        if line.text.startswith("-"):
            break
        pair = _split_key(line.text)
        if pair is None:
            raise YamlSubsetError(line.no, f"无法解析为 key: value -> {line.text!r}")
        key, rest = pair
        key = str(_parse_scalar(key, line.no)) if key else ""
        i += 1
        if rest:
            result[key] = _parse_scalar(rest, line.no)
        elif i < len(lines) and lines[i].indent > indent:
            value, i = _parse_block(lines, i, lines[i].indent)
            result[key] = value
        else:
            result[key] = None
    return result, i


def _parse_sequence(lines: list[_Line], i: int, indent: int) -> tuple[list[Any], int]:
    items: list[Any] = []
    while i < len(lines):
        line = lines[i]
        if line.indent < indent or not line.text.startswith("-"):
            break
        if line.indent > indent:
            raise YamlSubsetError(line.no, f"缩进不一致（期望 {indent}，实际 {line.indent}）")
        rest = line.text[1:]
        inner = rest.lstrip()
        offset = indent + 1 + (len(rest) - len(inner))
        if not inner:
            i += 1
            if i < len(lines) and lines[i].indent > indent:
                value, i = _parse_block(lines, i, lines[i].indent)
            else:
                value = None
            items.append(value)
            continue
        if _split_key(inner) is not None or inner.startswith("-"):
            # `- key: value` 或嵌套序列：把这一行改写成更深缩进的块首行
            lines[i] = _Line(line.no, offset, inner)
            value, i = _parse_block(lines, i, offset)
            items.append(value)
        else:
            items.append(_parse_scalar(inner, line.no))
            i += 1
    return items, i


def safe_load(text: str) -> Any:
    """解析 YAML 子集。顶层可以是 mapping 或 sequence。"""
    lines: list[_Line] = []
    for idx, raw in enumerate(text.splitlines(), start=1):
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        stripped = stripped.rstrip()
        if stripped.lstrip().startswith("\t"):
            raise YamlSubsetError(idx, "不允许用 Tab 缩进（YAML 规范要求空格）")
        body = stripped.lstrip()
        for bad in _UNSUPPORTED_LEAD:
            if body.startswith(bad):
                raise YamlSubsetError(
                    idx, f"不支持以 {bad!r} 开头的构造（锚点/别名/标签/块标量/多文档/合并键）"
                )
        indent = len(stripped) - len(body)
        lines.append(_Line(idx, indent, body))

    if not lines:
        return None
    value, i = _parse_block(lines, 0, lines[0].indent)
    if i != len(lines):
        raise YamlSubsetError(lines[i].no, f"多余的缩进内容 -> {lines[i].text!r}")
    return value

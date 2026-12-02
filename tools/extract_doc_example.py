"""从 docs/ARCHITECTURE.md §5.1.6 抽出 line3 示例，存成 fixtures/good/line3.yaml。

R-02 的验收就是这份示例本身必须校验通过 —— 之前它缺 mcu.rs485 链路，
文档里写着 `route: [mcu.rs485, plc.rs485_1]` 却没有任何 link 接得上。
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
src = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")

marker = "```yaml\nsite: line3\n"
start = src.find(marker)
if start < 0:
    raise SystemExit("没找到 §5.1.6 的 line3 示例")
start += len("```yaml\n")
end = src.find("\n```", start)
if end < 0:
    raise SystemExit("示例代码块没有闭合")

block = src[start:end] + "\n"
out = ROOT / "fixtures" / "good" / "line3.yaml"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(block, encoding="utf-8", newline="\n")
print(f"已写出 {out.relative_to(ROOT)}（{len(block.splitlines())} 行）")

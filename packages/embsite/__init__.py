"""embsite —— 面向 agent 的嵌入式现场工具包。

设计纪律（docs/ARCHITECTURE.md §3）：
1. 本包禁止 import 任何 harness SDK，禁止出现 DSH / Claude / OpenAI 字样。
2. 每个命令必须有 --json；人类可读输出是二等的。
3. 退出码与 error.code 是公开 API。
"""

__version__ = "0.0.1"

CONTRACT_VERSION = 1

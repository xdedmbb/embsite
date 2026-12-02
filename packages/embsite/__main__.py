"""`python -m embsite` 入口 —— 仓库克隆后无需安装即可运行（§13）。"""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())

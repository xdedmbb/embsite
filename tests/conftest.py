"""让 tests/ 能 import packages/ 下的包，无需先 pip install -e ."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "packages"))

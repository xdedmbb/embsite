"""错误类型与统一响应外壳（docs/ARCHITECTURE.md §5.5、R-22）。

响应外壳永远长这样，成功失败都一样：

    {ok, command, run_id, dry_run?, result, error, trace}

R-22 的教训：成功的 flash 响应有 run_id/command，dry-run 响应却没有，
于是消费者要写两套解析。这里从第一版就统一。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from .exits import Exit


def new_run_id() -> str:
    """ULID 风格：时间前缀 + 随机后缀，天然按时间可排序。"""
    ms = int(time.time() * 1000)
    return f"{ms:013d}{uuid.uuid4().hex[:10]}"


@dataclass
class EmbsiteError(Exception):
    code: str
    message: str
    hint: str | None = None
    exit_code: Exit = Exit.USAGE
    detail: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:  # pragma: no cover - 仅人类可读路径
        out = f"{self.code}: {self.message}"
        if self.hint:
            out += f"\n  hint: {self.hint}"
        return out

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.hint:
            d["hint"] = self.hint
        if self.detail:
            d["detail"] = self.detail
        return d


def envelope(
    command: str,
    *,
    ok: bool,
    run_id: str | None = None,
    result: Any = None,
    error: EmbsiteError | None = None,
    dry_run: bool | None = None,
) -> dict[str, Any]:
    """统一响应外壳。字段顺序固定，便于人眼与 diff 比对。"""
    env: dict[str, Any] = {
        "ok": ok,
        "command": command,
        "run_id": run_id or new_run_id(),
    }
    if dry_run is not None:
        env["dry_run"] = dry_run
    env["result"] = result
    env["error"] = error.to_dict() if error else None
    env["trace"] = {"run_id": env["run_id"]}
    return env

"""退出码表 —— 公开 API（docs/ARCHITECTURE.md §5.5）。

改动需 bump 次版本 + CHANGELOG。不要在这里加"临时"码。
"""

from __future__ import annotations

from enum import IntEnum


class Exit(IntEnum):
    OK = 0
    USAGE = 2

    PROBE_NOT_FOUND = 10
    TARGET_UNRESPONSIVE = 11
    FLASH_WRITE_FAILED = 12
    VERIFY_MISMATCH = 13
    TARGET_LOCKED = 14

    ASSERT_FAILED = 20
    CHANNEL_ABSENT = 21

    TOOL_MISSING = 30
    BUILD_FAILED = 31
    ARTIFACT_STALE = 32
    BUILD_UNVERIFIED = 33
    ARTIFACT_MISMATCH = 34

    TOPO_UNREACHABLE = 35
    OUT_OF_RANGE = 36
    ADDRESSING_UNVERIFIED = 37
    ADDRESSING_CONFLICT = 38
    STALE_MIRROR = 39

    SAFETY_REFUSED = 40


#: 拓扑校验失败一律用 35（评审 W1 验收：validate 失败 -> 35）。
#: 具体原因在 error.code 里区分（TOPO_DUAL_MASTER 等），不在退出码上区分。
EXIT_FOR_TOPO = Exit.TOPO_UNREACHABLE

"""Capability-based 權限系統（Day 22）。

兩個概念分清楚：
- Scope：工具「需要什麼資格」+ session「持有什麼資格」(authorization)
- enforcement（scope ⊆ session）留待 Day 23，在 agent loop 執行工具前檢查

注意：scope 回答「准不准呼叫這個工具」，不回答「呼叫後能碰到什麼」——
後者是工具內部的 sandbox（見 file_tool.py 的 read_file 強化）。兩層互補，
缺一不可：有 READ_LOCAL 的 session 仍可能 read_file('../../etc/passwd')，
那是 sandbox 的職責，不是 scope 的。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Scope(str, Enum):
    """工具執行所需的能力範疇。"""

    READ_LOCAL = "read_local"  # 讀本地檔案
    WRITE_LOCAL = "write_local"  # 寫本地檔案
    EXTERNAL_API = "external_api"  # 呼叫外部 API（含 LLM、retrieve embedding）
    SENSITIVE = "sensitive"  # 敏感操作（send_email 之類）
    SYSTEM = "system"  # 系統級（最高，預設沒人有）


@dataclass(frozen=True)
class Session:
    """一次對話的能力容器。持有可用 scope 列表。

    Day 22：scope 暫時硬編碼（plan 說的）。Month 2 接 user model 後，
    scope 由使用者角色決定。frozen=True：session 建立後 scope 不可變，
    避免 agent loop 跑到一半被竄改（這本身是個安全考量）。
    """

    scopes: frozenset[Scope] = field(default_factory=frozenset)

    def can(self, required: frozenset[Scope]) -> bool:
        """session 是否擁有某工具需要的全部 scope（Day 23 enforcement 會用）。"""
        return required <= self.scopes


# 預設 session：最小權限原則（principle of least privilege）。
# 給讀本地 + 外部 API（agent 基本運作需要：retrieve 要 embedding API），
# 但「不給」SENSITIVE / WRITE_LOCAL / SYSTEM——這些要明確授權。
DEFAULT_SESSION = Session(scopes=frozenset({Scope.READ_LOCAL, Scope.EXTERNAL_API}))

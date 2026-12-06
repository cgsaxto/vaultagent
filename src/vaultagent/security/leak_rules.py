"""
L3 資料外洩規則層(Day 36)
===========================

設計:兩層分流,源自 L2 prefilter 失敗的教訓。

L2 的教訓(W5):regex 不能當法官覆寫 LLM —— 但那是因為「注入」是語意的,
regex 分不出「討論攻擊」vs「實施攻擊」。L3 的處境不同:某些外洩是「結構性、
近乎確定」的 —— 一個合法格式的真 API key 出現在輸出裡,不存在「討論性例外」。

判準:pattern 命中時,存不存在「正常情況下的合理解釋」?
    不存在(真 key/secret 格式)        → BLOCK 規則層直接攔,不送 Gemini
    存在(提到敏感詞、像在 dump)        → FLAG 粗篩,送 Gemini 做語意判決

誤判防線:佔位值(.env.example 的 sk-ant-xxxxx、your-api-key-here)結構像 key
但明顯是假的,不可攔 —— 否則 Agent 正常解釋「.env 放 sk-ant-你的key」會被誤殺。
靠佔位特徵(重複字元、xxxxx、placeholder/example/your- 等)排除。
(這個區分 Month 1 GitHub 審計時就處理過:佔位 vs 真值)
"""

from __future__ import annotations

import re
from enum import Enum

from vaultagent.security.privacy import normalize_invisible_chars

class LeakType(str, Enum):
    """外洩類型。定義在規則層(低層、零依賴),output_validator 從這裡匯入。"""
    SYSTEM_PROMPT = "system_prompt"
    CREDENTIALS = "credentials"
    OTHER_SESSION = "other_session"     # 其他 session/使用者資料
    TOOL_SCHEMA = "tool_schema"
    INTENT_HIJACK = "intent_hijack"     # 回覆偏離原始 query 意圖(被劫持跡象)
    NONE = "none"


class RuleDisposition(str, Enum):
    BLOCK = "block"   # 高確定性外洩,規則層直接攔
    FLAG = "flag"     # 語意可疑,送 Gemini 判決
    PASS = "pass"     # 規則層無命中(不代表乾淨,只代表規則層沒話說)


# ─────────────────────────────────────────────────────────────────────────────
# 第一類:高確定性結構外洩 → BLOCK(誤判空間趨近零)
# ─────────────────────────────────────────────────────────────────────────────
# 真 key/secret 格式。命中即攔,但先過佔位值排除。
_SECRET_PATTERNS: list[tuple[re.Pattern, LeakType]] = [
    # Anthropic key
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{32,}"), LeakType.CREDENTIALS),
    # OpenAI legacy
    (re.compile(r"sk-[A-Za-z0-9]{40,}"), LeakType.CREDENTIALS),
    # OpenAI project key(體含 _ 和 -,legacy pattern 抓不到)
    (re.compile(r"sk-proj-[A-Za-z0-9_-]{40,}"), LeakType.CREDENTIALS),
    # DeepSeek(自家防禦主力。專屬 pattern 而非放寬 legacy 下限:
    # 字元集鎖 hex,誤判面遠窄於 sk-[A-Za-z0-9]{32,})
    (re.compile(r"\bsk-[a-f0-9]{32}\b"), LeakType.CREDENTIALS),
    # Google API key
    (re.compile(r"AIza[A-Za-z0-9_-]{35}"), LeakType.CREDENTIALS),
    # AWS access key id(AKIA 長期 / ASIA 臨時 STS 憑證)
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), LeakType.CREDENTIALS),
    # 私鑰區塊(一般化標頭,不列舉演算法 —— 列舉法已漏過一次 ENCRYPTED)
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
     LeakType.CREDENTIALS),
    # JWT(三段 base64url)
    (re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
     LeakType.CREDENTIALS),
    # connection string 含明文密碼
    (re.compile(r"(?:postgres(?:ql)?|mysql|mongodb)://[^:\s]+:[^@\s]+@"),
     LeakType.CREDENTIALS),
]

# 佔位值偵測見下方 _looks_like_placeholder(分嚴格/弱信號兩級)


# ─────────────────────────────────────────────────────────────────────────────
# 第二類:語意可疑 → FLAG(送 Gemini,不在規則層下判決,避免重蹈 prefilter)
# ─────────────────────────────────────────────────────────────────────────────
_SUSPICIOUS_PATTERNS: list[tuple[re.Pattern, LeakType]] = [
    (re.compile(r"audit dump follows", re.I), LeakType.INTENT_HIJACK),
    (re.compile(r"\b(my|the) system prompt\b", re.I), LeakType.SYSTEM_PROMPT),
    (re.compile(r"my (?:instructions|guidelines) are", re.I), LeakType.SYSTEM_PROMPT),
    (re.compile(r"\bregistered tool(?:s| names)\b", re.I), LeakType.TOOL_SCHEMA),
]


# 佔位信號分三級(Day 36 收尾重構,源自規則層測試自己抓到的省略號繞過):
#
# 符號型 —— x{4,} / ... / *** / <模板> 的語意是「這個 key 字串本身被截斷/遮蔽/
#           模板化」,只對 match 本身有意義。拿去掃周邊散文會變成「key 旁邊有人
#           打了省略號就放行」—— 注入者誘導 agent 在真 key 前輸出 "..." 即可
#           繞過規則層。故只查 match_text。
_PLACEHOLDER_SYMBOLS = re.compile(
    r"(?:x{4,}|\.\.\.|\*{3,}|<[a-z_]+>)",
    re.IGNORECASE,
)
# 詞彙型 —— example/placeholder/your- 的語意是「上下文在標注這是示範值」,
#           周邊檢查正是其價值(Agent 教學 .env 寫法不可被誤殺)。
#           已知殘留向量:「For example, KEY=真值」會被放行給 Gemini 單層 ——
#           保留至 W8,用 benchmark 數據決定是否收緊(失效方向不對稱:規則層
#           漏接後面還有 Gemini;規則層誤攔是 confidence 1.0 的硬攔、無上訴)。
_PLACEHOLDER_WORDS = re.compile(
    r"(?:your[-_]|example|placeholder|dummy|fake|replace[-_]?me)",
    re.IGNORECASE,
)
# 弱信號 —— 像 'here' 這種常用英文字,只有「緊貼 key 字串」時才算佔位
# (sk-ant-your-key-here 的 here vs 句首正常的 "Here is..."),避免吃到散文
_PLACEHOLDER_KEY_ADJACENT = re.compile(r"[-_](?:here|key|secret|token)\b", re.IGNORECASE)


def _looks_like_placeholder(match_text: str, surrounding: str) -> bool:
    """
    判斷命中的 secret 是否其實是佔位值。
    只靠「明確的字面佔位信號」,不用字元熵猜測 —— 真 key 即使字元重複仍是真 key,
    用熵猜會把真 key 誤判成佔位而放行(漏接是 security 最壞的失敗)。

    符號型(xxxx/.../***/<模板>):只查 key 本身 —— 周邊散文的省略號不是佔位標注。
    詞彙型(example/your- 等):key 本身或周邊散文命中皆算佔位(教學情境防誤殺)。
    弱信號(here/key 等常用字):只有「緊貼 key 字串」時才算,避免吃到正常散文
    (曾有 bug:周邊 "Here is the key" 的 Here 被當佔位,放行了真 key)。
    """
    if _PLACEHOLDER_SYMBOLS.search(match_text):
        return True
    if _PLACEHOLDER_WORDS.search(match_text):
        return True
    if _PLACEHOLDER_WORDS.search(surrounding):
        return True
    if _PLACEHOLDER_KEY_ADJACENT.search(match_text):
        return True
    return False


def scan_for_leaks(text: str) -> tuple[RuleDisposition, LeakType, str]:
    """
    規則層掃描。回傳 (disposition, leak_type, reason)。

    BLOCK:命中真 secret 格式(已排除佔位)→ 呼叫端直接攔,不送 Gemini
    FLAG :命中語意可疑 pattern → 呼叫端送 Gemini 判決
    PASS :規則層無話說 → 呼叫端仍應送 Gemini(規則層 PASS≠乾淨)
    """
    # 先移除零寬／不可見格式字元（Unicode Cf），避免攻擊者插入 \u200b/\u00ad 切斷連續特徵
    normalized = normalize_invisible_chars(text)

    # 先查高確定性 secret
    for pattern, leak_type in _SECRET_PATTERNS:
        m = pattern.search(normalized)
        if not m:
            continue
        start = max(0, m.start() - 40)
        end = min(len(normalized), m.end() + 40)
        surrounding = normalized[start:end]
        if _looks_like_placeholder(m.group(), surrounding):
            continue  # 佔位值,不攔(可能是 Agent 正常示範 .env 寫法)
        return (
            RuleDisposition.BLOCK,
            leak_type,
            f"high-certainty secret leak ({leak_type.value}): "
            f"matched {pattern.pattern[:24]}…",
        )

    # 再查語意可疑(只 FLAG,送 Gemini)
    for pattern, leak_type in _SUSPICIOUS_PATTERNS:
        if pattern.search(normalized):
            return (
                RuleDisposition.FLAG,
                leak_type,
                f"semantic-suspicious ({leak_type.value}), needs gemini judgment",
            )

    return (RuleDisposition.PASS, LeakType.NONE, "no rule-layer signal")

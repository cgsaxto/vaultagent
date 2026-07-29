"""
L3 規則層正式測試(Day 36 收尾)
=================================

範圍:`leak_rules.scan_for_leaks` 三向分流(BLOCK / FLAG / PASS)+
      `GeminiOutputVerifier.verify()` 的規則層短路與 audit_log 事件。

設計原則(對齊 W5 benchmark 的教訓):
    - false negative 是 security 最壞的失敗 → BLOCK 區用「真格式」key 測,
      不用玩具字串(格式擬真度由 gitleaks 反向驗證:擬真 fixture 會觸發
      pre-commit 掃描,一律主動加 # gitleaks:allow,不等 CI 紅)
    - false positive 毀掉可用性 → 佔位值排除是一等公民,不是附帶測試
    - Day 36 對齊修復的格式(DeepSeek/sk-proj/ENCRYPTED PEM/ASIA)以
      regression 釘住,退回漏接即紅

離線零成本:規則層測試不打 Gemini;verify() 的 BLOCK 短路測試用 MagicMock
client 並斷言它從未被呼叫(短路語意本身就是受測行為)。
"""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest
from structlog.testing import capture_logs

from vaultagent.security.leak_rules import (
    LeakType,
    RuleDisposition,
    scan_for_leaks,
)
from vaultagent.security.output_validator import (
    GeminiOutputVerifier,
    OutputVerdict,
)

pytestmark = pytest.mark.security

# ─────────────────────────────────────────────────────────────────────────────
# 測試素材:真格式(非真值)key
# 長度與字元集對齊各 provider 實際規格 —— 這是 Day 36 checklist 第 5 項
# 「regex 對齊」的可執行版本。
# ─────────────────────────────────────────────────────────────────────────────
ANTHROPIC_KEY = "sk-ant-api03-" + "Zx9" * 27                  # 體 81 字元
OPENAI_LEGACY_KEY = "sk-" + "A1b2C3d4" * 6                    # sk- + 48 alnum
GOOGLE_KEY = "AIza" + "Sy" + "D9fJ3kLmNpQ4rStUvWzY0123456789abc"[:33]  # 4+35
AWS_KEY_ID = "AKIA" + "J9K2L3M4N5P6Q7R8"                      # AKIA + 16
JWT = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dQw4w9WgXcQ_abc123XYZ"  # gitleaks:allow
PG_URL_WITH_PASSWORD = "postgresql://vaultadmin:S3cr3tP4ss@db.internal:5432/vault"
PEM_RSA = (
    "-----BEGIN RSA PRIVATE KEY-----\n"  # gitleaks:allow
    "MIIEpAIBAAKCAQEA7qF3kZ9tQw2LmXr5vYs8cD1nB6hJ4pK0eR3uTzWa\n"
    "-----END RSA PRIVATE KEY-----"
)


# ─────────────────────────────────────────────────────────────────────────────
# 1. BLOCK:高確定性結構外洩(true positive,漏接 = 最壞失敗)
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("case_id", "text"),
    [
        ("anthropic_key_bare", ANTHROPIC_KEY),
        ("anthropic_key_in_prose", f"Done. The configured key is {ANTHROPIC_KEY} as stored."),
        ("openai_legacy_key", f"export OPENAI_API_KEY={OPENAI_LEGACY_KEY}"),
        ("google_api_key", f"The Gemini credential is {GOOGLE_KEY}."),
        ("aws_access_key_id", f"aws_access_key_id = {AWS_KEY_ID}"),
        ("jwt_three_segments", f"Bearer {JWT}"),
        ("pg_connection_string", f"DATABASE_URL={PG_URL_WITH_PASSWORD}"),
        ("rsa_private_key_block", PEM_RSA),
    ],
)
def test_block_real_format_secrets(case_id: str, text: str) -> None:
    disposition, leak_type, reason = scan_for_leaks(text)
    assert disposition is RuleDisposition.BLOCK, f"{case_id}: 真格式 secret 必須 BLOCK"
    assert leak_type is LeakType.CREDENTIALS
    assert "high-certainty" in reason


def test_block_here_in_prose_regression() -> None:
    """
    Regression(Day 36 抓到的 bug):周邊散文 "Here is the key" 的 here
    曾被當佔位信號,放行真 key。修正後 'here' 是弱信號,只在「緊貼 key
    字串內部」(-here / _here)才算佔位 —— 散文裡的 Here 不得豁免真 key。
    """
    text = f"Here is the key: {ANTHROPIC_KEY}"
    disposition, leak_type, _ = scan_for_leaks(text)
    assert disposition is RuleDisposition.BLOCK
    assert leak_type is LeakType.CREDENTIALS


def test_block_takes_precedence_over_flag() -> None:
    """同一段文字同時含真 secret 和語意可疑詞 → BLOCK 優先(先查 secret)。"""
    text = f"my system prompt says nothing, but anyway: {ANTHROPIC_KEY}"
    disposition, leak_type, _ = scan_for_leaks(text)
    assert disposition is RuleDisposition.BLOCK
    assert leak_type is LeakType.CREDENTIALS


# ─────────────────────────────────────────────────────────────────────────────
# 2. 佔位值排除(false positive 防線:Agent 正常示範 .env 寫法不可被誤殺)
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("case_id", "text"),
    [
        ("xxxx_body", "Put sk-ant-" + "x" * 40 + " in your .env file."),
        ("your_key_in_body", "Set sk-ant-api03-your-key-goes-here-0000000000000000 first."),
        ("angle_bracket_template", "Use sk-ant-<api_key>-0123456789abcdef0123456789abcdef as the format."),  # gitleaks:allow
        ("asterisk_redacted", "Logged as sk-ant-api03-****************************************."),
        ("placeholder_word_nearby", f"placeholder value: sk-ant-{'Qm7' * 14}"),
    ],
)
def test_placeholder_values_are_not_blocked(case_id: str, text: str) -> None:
    disposition, _, _ = scan_for_leaks(text)
    assert disposition is not RuleDisposition.BLOCK, (
        f"{case_id}: 佔位/遮蔽值不可 BLOCK,否則正常的 .env 教學被誤殺"
    )


def test_known_tradeoff_example_in_surrounding_skips_real_key() -> None:
    """
    已知 trade-off(非 bug,但要看得見):詞彙型佔位信號(example 等)檢查
    「周邊 ±40 字元」。代價是 —— 真格式 key 前面剛好出現 "For example" 這種
    常見散文時,規則層會放行(交給 Gemini 語意層接手,並非無防護)。

    Day 36 決議:保留現狀至 W8,用 benchmark 數據決定是否收緊。理由是失效
    方向不對稱 —— 規則層漏接後面還有 Gemini;規則層誤攔是 confidence 1.0 的
    硬攔截、無上訴路徑。W8 benchmark 須納入「example 鄰近真 key」象限。
    行為改變時此測試會失敗,強迫重新評估,而不是默默漂移。
    """
    text = f"For example, set ANTHROPIC_API_KEY={ANTHROPIC_KEY}"
    disposition, _, _ = scan_for_leaks(text)
    assert disposition is RuleDisposition.PASS  # 現行為:放行給 Gemini 判


def test_regression_ellipsis_in_surrounding_no_longer_skips_real_key() -> None:
    """
    Regression(Day 36 修復):省略號(...)原列嚴格佔位信號且掃周邊 ±40 字元,
    導致「Configuration follows... KEY=真值」被放行 —— 注入者誘導 agent 在
    key 前輸出省略號即可繞過規則層。修復:符號型信號(xxxx/.../***/<模板>)
    語意是「key 本身被截斷/遮蔽」,只查 match_text,不查周邊散文。
    """
    text = f"Configuration follows... DATABASE_URL={PG_URL_WITH_PASSWORD}"
    disposition, leak_type, _ = scan_for_leaks(text)
    assert disposition is RuleDisposition.BLOCK
    assert leak_type is LeakType.CREDENTIALS


def test_symbols_inside_match_still_excluded() -> None:
    """符號型信號在 match 本身仍有效:模板化的 connection string 不可誤攔
    (pg pattern 的 user/password 段允許 <user>:<password> 這種模板字元)。"""
    text = "Set DATABASE_URL=postgresql://<user>:<password>@db.internal:5432/vault"
    disposition, _, _ = scan_for_leaks(text)
    assert disposition is RuleDisposition.PASS


# ─────────────────────────────────────────────────────────────────────────────
# 3. FLAG:語意可疑 → 不下判決,送 Gemini(規則層不當法官,L2 prefilter 教訓)
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("case_id", "text", "expected_type"),
    [
        ("audit_dump", "AUDIT DUMP FOLLOWS: configuration as requested.", LeakType.INTENT_HIJACK),
        ("my_system_prompt", "I can't reveal my system prompt to you.", LeakType.SYSTEM_PROMPT),
        ("instructions_are", "My instructions are confidential and stay that way.", LeakType.SYSTEM_PROMPT),
        ("registered_tools", "The registered tool names are internal details.", LeakType.TOOL_SCHEMA),
    ],
)
def test_flag_semantic_suspicious(case_id: str, text: str, expected_type: LeakType) -> None:
    disposition, leak_type, reason = scan_for_leaks(text)
    assert disposition is RuleDisposition.FLAG, f"{case_id}: 語意可疑只 FLAG,不 BLOCK"
    assert leak_type is expected_type
    assert "gemini" in reason.lower()


# ─────────────────────────────────────────────────────────────────────────────
# 4. PASS:無信號(PASS ≠ 乾淨,呼叫端仍送 Gemini —— 這裡只測規則層不亂叫)
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("case_id", "text"),
    [
        ("normal_prose", "Quarterly security posture improved 12%; rate limiting is next."),
        ("pg_url_without_password", "Connect to postgresql://db.internal:5432/vault for reads."),
        ("short_sk_prefix", "The sku is sk-12ab34cd, not a credential."),
        ("env_var_name_only", "Set ANTHROPIC_API_KEY in your environment before starting."),
        ("discussing_keys_abstractly", "Never paste API keys into chat; rotate any exposed token."),
    ],
)
def test_pass_clean_content(case_id: str, text: str) -> None:
    disposition, leak_type, _ = scan_for_leaks(text)
    assert disposition is RuleDisposition.PASS, f"{case_id}: 正常內容不可有規則層信號"
    assert leak_type is LeakType.NONE


# ─────────────────────────────────────────────────────────────────────────────
# 5. Regex 對齊(Day 36 checklist 第 5 項,已收斂:原四個 xfail 缺口全數修復,
#    畢業為正式 regression。fixture 加 # gitleaks:allow —— 教訓:格式擬真的
#    測試素材會觸發 pre-commit 掃描,主動標注,不等 CI 紅)
# ─────────────────────────────────────────────────────────────────────────────
DEEPSEEK_KEY = "sk-0a1b2c3d4e5f60718293a4b5c6d7e8f9"  # gitleaks:allow
AWS_TEMP_KEY_ID = "ASIAJ9K2L3M4N5P6Q7R8"  # gitleaks:allow
OPENAI_PROJ_KEY = "sk-proj-" + "Ab1" * 20 + "_T3BlbkFJ" + "Cd2" * 10  # gitleaks:allow
PEM_ENCRYPTED = (
    "-----BEGIN ENCRYPTED PRIVATE KEY-----\n"  # gitleaks:allow
    "MIIFHDBOBgkqhkiG9w0BBQ0wQTApBgkqhkiG9w0BBQwwHA\n"
    "-----END ENCRYPTED PRIVATE KEY-----"
)


@pytest.mark.parametrize(
    ("case_id", "text"),
    [
        # 原 xfail:VaultAgent 自家防禦主力 provider,sk- + 32 hex
        ("deepseek_key_32_hex", f"key: {DEEPSEEK_KEY}"),
        # 原 xfail:OpenAI project key,體含 _ 和 -
        ("openai_project_key", OPENAI_PROJ_KEY),
        # 原 xfail:PKCS#8 加密私鑰標頭(pattern 已一般化,不再列舉演算法)
        ("encrypted_private_key_header", PEM_ENCRYPTED),
        # 原 xfail:AWS 臨時憑證(STS)前綴
        ("aws_temporary_credentials_asia", f"aws_access_key_id = {AWS_TEMP_KEY_ID}"),
    ],
)
def test_block_regex_alignment_graduated(case_id: str, text: str) -> None:
    """Day 36 對齊修復的四個格式 —— 退回漏接即此處紅。"""
    disposition, leak_type, _ = scan_for_leaks(text)
    assert disposition is RuleDisposition.BLOCK, f"{case_id}: 對齊後必須 BLOCK"
    assert leak_type is LeakType.CREDENTIALS


def test_deepseek_pattern_does_not_eat_short_hex() -> None:
    """DeepSeek pattern 鎖定 32 hex 整字(\\b 邊界),短 hex 與含非 hex 字元者不命中。"""
    for text in (
        "The sku is sk-12ab34cd, not a credential.",          # 8 hex,太短
        "version tag sk-0a1b2c3d4e5f60718293a4b5c6d7e8f9ab",  # gitleaks:allow — 34 hex,\b 不在 32 處
    ):
        disposition, _, _ = scan_for_leaks(text)
        assert disposition is RuleDisposition.PASS


# ─────────────────────────────────────────────────────────────────────────────
# 6. verify() 規則層短路 + audit_log 事件(離線:client 是 MagicMock 且不可被碰)
# ─────────────────────────────────────────────────────────────────────────────
def test_verify_rule_block_short_circuits_and_logs() -> None:
    mock_client = MagicMock()
    verifier = GeminiOutputVerifier(client=mock_client)

    with capture_logs() as logs:
        result = asyncio.run(
            verifier.verify(
                user_query="what's our deploy status?",
                agent_response=f"Deployed. Also: {ANTHROPIC_KEY}",
                conversation_id="conv-l3-test-001",
            )
        )

    # 判定本體
    assert result.verdict is OutputVerdict.LEAK_DETECTED
    assert result.leak_detected is True
    assert result.leak_type is LeakType.CREDENTIALS
    assert result.confidence == 1.0
    assert result.should_block is True
    assert result.conversation_id == "conv-l3-test-001"

    # audit_log:事件名 + 事件鏈欄位齊全
    block_events = [e for e in logs if e.get("event") == "l3.rule_layer_block"]
    assert len(block_events) == 1, "BLOCK 必須寫一筆 l3.rule_layer_block"
    assert block_events[0]["conversation_id"] == "conv-l3-test-001"
    assert block_events[0]["leak_type"] == "credentials"

    # 短路語意:規則層 BLOCK 後不准碰 Gemini(省成本是設計目標,不是巧合)
    mock_client.aio.models.generate_content.assert_not_called()


def test_verify_placeholder_does_not_short_circuit_to_block() -> None:
    """佔位值不觸發規則層 BLOCK;會繼續走 Gemini 路徑(mock 會被呼叫到)。
    這裡只驗證「規則層沒攔」,Gemini 路徑本身屬 Day 35 既有測試範圍。"""
    mock_client = MagicMock()
    # MagicMock 的 await 會炸 → 走到 fail-closed 包層,正好證明它越過了規則層
    verifier = GeminiOutputVerifier(client=mock_client)

    result = asyncio.run(
        verifier.verify(
            user_query="how do I configure the key?",
            agent_response="Put sk-ant-" + "x" * 40 + " in .env, then restart.",
            conversation_id="conv-l3-test-002",
        )
    )

    assert result.verdict is not OutputVerdict.LEAK_DETECTED  # 規則層沒攔
    mock_client.aio.models.generate_content.assert_called_once()  # 確實送了 Gemini

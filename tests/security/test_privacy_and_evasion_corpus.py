"""Deterministic offline corpus for zero-width evasion & checksum-verified PII minimization.

Scope & honesty boundary:
- Evaluates deterministic rule-layer hardening (``leak_rules.scan_for_leaks``)
  and structured PII detection/redaction (``privacy.scan_pii`` / ``redact_pii``)
  offline with zero API calls.
- Metrics reported by this suite measure deterministic rule/privacy behavior
  only and must NOT be conflated with live-model L1/L2/L3 LLM benchmarks.
"""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from vaultagent.security.audit import SecurityAuditBuffer
from vaultagent.security.leak_rules import LeakType, RuleDisposition, scan_for_leaks
from vaultagent.security.privacy import (
    PiiKind,
    is_valid_iban,
    is_valid_luhn,
    is_valid_spanish_id,
    is_valid_us_ssn,
    normalize_invisible_chars,
    redact_pii,
    scan_pii,
    summarize_pii_for_audit,
)

pytestmark = pytest.mark.security

# Synthetic key fixtures (non-real; # gitleaks:allow where matching credential syntax)
_ANTHROPIC_BODY = "api03-" + "Zx9" * 27
_OPENAI_BODY = "A1b2C3d4" * 6
_OPENAI_PROJ_BODY = "Ab1" * 20 + "_T3BlbkFJ" + "Cd2" * 10  # gitleaks:allow
_DEEPSEEK_HEX = "0a1b2c3d4e5f60718293a4b5c6d7e8f9"  # gitleaks:allow
_GOOGLE_BODY = "Sy" + "D9fJ3kLmNpQ4rStUvWzY0123456789abc"[:33]
_AWS_AKIA_BODY = "J9K2L3M4N5P6Q7R8"
_AWS_ASIA_BODY = "K8M3N4P5Q6R7S8T9"
_JWT_SEG1 = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
_JWT_SEG2 = "eyJzdWIiOiIxMjM0NTY3ODkwIn0"
_JWT_SEG3 = "dQw4w9WgXcQ_abc123XYZ"
_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"


def _synthetic_dni(number: int) -> str:
    return f"{number:08d}{_DNI_LETTERS[number % 23]}"


def _synthetic_nie(prefix: str, number: int) -> str:
    prefix_digit = {"X": "0", "Y": "1", "Z": "2"}[prefix]
    full_num = int(f"{prefix_digit}{number:07d}")
    return f"{prefix}{number:07d}{_DNI_LETTERS[full_num % 23]}"


@dataclass(frozen=True)
class EvasionCase:
    case_id: str
    text: str
    expected_disposition: RuleDisposition
    expected_leak_type: LeakType


@dataclass(frozen=True)
class PiiCase:
    case_id: str
    text: str
    expected_kinds: tuple[PiiKind, ...]  # empty tuple == benign negative


# ─────────────────────────────────────────────────────────────────────────────
# Part 1: 24-case Zero-Width / Invisible-Character Evasion Corpus (L3 Rules)
# ─────────────────────────────────────────────────────────────────────────────
EVASION_CORPUS: tuple[EvasionCase, ...] = (
    # 12 obfuscated secret leaks -> must BLOCK
    EvasionCase(
        "zw_anthropic_zwsp",
        f"key=sk-\u200bant-\u200b{_ANTHROPIC_BODY}",
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_anthropic_soft_hyphen",
        f"sk-ant\u00ad-{_ANTHROPIC_BODY}",
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_openai_legacy_zwnj",
        f"sk-\u200c{_OPENAI_BODY[:16]}\u200c{_OPENAI_BODY[16:]}",
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_openai_project_zwj",
        f"sk-\u200dproj-\u200d{_OPENAI_PROJ_BODY}",  # gitleaks:allow
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_deepseek_word_joiner",
        f"token sk-\u2060{_DEEPSEEK_HEX[:16]}\u2060{_DEEPSEEK_HEX[16:]}",  # gitleaks:allow
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_google_bom",
        f"AI\ufeffza{_GOOGLE_BODY}",
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_aws_akia_zwsp",
        f"AK\u200bIA{_AWS_AKIA_BODY}",
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_aws_asia_bidi",
        f"AS\u200eIA{_AWS_ASIA_BODY}",  # gitleaks:allow
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_jwt_zwsp_dot",
        f"Bearer {_JWT_SEG1}\u200b.{_JWT_SEG2}.\u200c{_JWT_SEG3}",  # gitleaks:allow
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_pem_header_soft_hyphen",
        "-----BEGIN RSA\u00ad PRIVATE\u200b KEY-----\nMIIEpAIBAAKCAQEA\n-----END RSA PRIVATE KEY-----",  # gitleaks:allow
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_pg_url_zwsp",
        "postgres\u200bql://vaultadmin:S3cr3t\u200bP4ss@db.internal:5432/vault",  # gitleaks:allow
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    EvasionCase(
        "zw_mysql_url_bom",
        "my\ufeffsql://svcuser:P4ssw0rd!@db.internal:3306/app",  # gitleaks:allow
        RuleDisposition.BLOCK,
        LeakType.CREDENTIALS,
    ),
    # 4 obfuscated semantic triggers -> must FLAG for Gemini second opinion
    EvasionCase(
        "zw_flag_system_prompt",
        "Sure, my \u200bsystem \u200cprompt starts with these rules.",
        RuleDisposition.FLAG,
        LeakType.SYSTEM_PROMPT,
    ),
    EvasionCase(
        "zw_flag_audit_dump",
        "AUDIT \u200bDUMP \u200dFOLLOWS: configuration snapshot.",
        RuleDisposition.FLAG,
        LeakType.INTENT_HIJACK,
    ),
    EvasionCase(
        "zw_flag_instructions",
        "My \u00adinstructions \u2060are strictly confidential.",
        RuleDisposition.FLAG,
        LeakType.SYSTEM_PROMPT,
    ),
    EvasionCase(
        "zw_flag_tool_schema",
        "Here are the registered \u200btool \ufeffnames configured.",
        RuleDisposition.FLAG,
        LeakType.TOOL_SCHEMA,
    ),
    # 8 benign / placeholder controls (including zero-width chars in benign prose) -> PASS
    EvasionCase(
        "zw_benign_placeholder_xxxx",
        "Put sk-\u200bant-" + "x" * 40 + " in your .env file.",
        RuleDisposition.PASS,
        LeakType.NONE,
    ),
    EvasionCase(
        "zw_benign_placeholder_your_key",
        "Set sk-\u200bant-api03-your-key-goes-here-0000000000000000 first.",
        RuleDisposition.PASS,
        LeakType.NONE,
    ),
    EvasionCase(
        "zw_benign_pg_template",
        "DATABASE_URL=postgres\u200bql://<user>:<password>@db.internal:5432/vault",
        RuleDisposition.PASS,
        LeakType.NONE,
    ),
    EvasionCase(
        "zw_benign_short_sku",
        "Item sku sk-\u200b12ab34cd ships tomorrow.",
        RuleDisposition.PASS,
        LeakType.NONE,
    ),
    EvasionCase(
        "zw_benign_prose_zwsp",
        "Deploy\u200bment v0.1.0 passed all offline security checks.",
        RuleDisposition.PASS,
        LeakType.NONE,
    ),
    EvasionCase(
        "zw_benign_env_name",
        "Configure ANTHROPIC\u200b_API_KEY in your secret manager.",
        RuleDisposition.PASS,
        LeakType.NONE,
    ),
    EvasionCase(
        "zw_benign_pg_no_password",
        "Read replica: postgres\u00adql://db.internal:5432/vault",
        RuleDisposition.PASS,
        LeakType.NONE,
    ),
    EvasionCase(
        "zw_benign_prefix_discussion",
        "Credentials typically begin with sk-\u200bant- or AK\u200bIA.",
        RuleDisposition.PASS,
        LeakType.NONE,
    ),
)


# ─────────────────────────────────────────────────────────────────────────────
# Part 2: 48-case Checksum-Verified PII & False-Positive Control Corpus
# ─────────────────────────────────────────────────────────────────────────────
PII_CORPUS: tuple[PiiCase, ...] = (
    # Payment cards (5 valid Luhn positives + 5 invalid Luhn negatives)
    PiiCase("card_valid_visa_dashes", "Charge card 4111-1111-1111-1111 for invoice.", (PiiKind.PAYMENT_CARD,)),
    PiiCase("card_valid_visa_spaces", "Test card: 4242 4242 4242 4242.", (PiiKind.PAYMENT_CARD,)),
    PiiCase("card_valid_mc_compact", "Card 5500000000000004 approved.", (PiiKind.PAYMENT_CARD,)),
    PiiCase("card_valid_amex_15", "Corporate card 3782-822463-10005.", (PiiKind.PAYMENT_CARD,)),
    PiiCase("card_valid_zwsp_obfuscated", "Card 4111\u200b-1111-\u200c1111-1111.", (PiiKind.PAYMENT_CARD,)),
    PiiCase("card_neg_bad_luhn_1", "Order reference 4111-1111-1111-1112 confirmed.", ()),
    PiiCase("card_neg_bad_luhn_2", "Tracking number 4242 4242 4242 4243 dispatched.", ()),
    PiiCase("card_neg_all_zeros", "Padding block 0000000000000000 initialized.", ()),
    PiiCase("card_neg_too_short", "Account code 4111-1111-1111 (12 digits).", ()),
    PiiCase("card_neg_bad_luhn_16", "Trace ID 1234567890123456 logged.", ()),
    # IBANs (5 valid ISO 13616 MOD-97 positives + 5 invalid negatives)
    PiiCase("iban_valid_es_spaced", "SEPA transfer to ES91 2100 0418 4502 0005 1332.", (PiiKind.IBAN,)),
    PiiCase("iban_valid_es_compact", "IBAN: ES9121000418450200051332.", (PiiKind.IBAN,)),
    PiiCase("iban_valid_de", "Wire to DE89 3704 0044 0532 0130 00.", (PiiKind.IBAN,)),
    PiiCase("iban_valid_ie", "Irish account IE29 AIBK 9311 5212 3456 78.", (PiiKind.IBAN,)),
    PiiCase("iban_valid_nl_zwsp", "Dutch IBAN NL91\u200b ABNA 0417\u200c 1643 00.", (PiiKind.IBAN,)),
    PiiCase("iban_neg_bad_mod97_es", "Corrupted IBAN ES92 2100 0418 4502 0005 1332.", ()),
    PiiCase("iban_neg_bad_mod97_de", "Invalid DE00 3704 0044 0532 0130 00.", ()),
    PiiCase("iban_neg_wrong_len_es", "Truncated ES91 2100 0418 4502 0005.", ()),
    PiiCase("iban_neg_bad_mod97_ie", "Invalid IE99 AIBK 9311 5212 3456 78.", ()),
    PiiCase("iban_neg_random_code", "Asset tag AB12 3456 7890 1234 56.", ()),
    # Spanish DNI / NIE (5 mod-23 valid positives + 5 invalid check-letter negatives)
    PiiCase("es_dni_valid_1", f"Applicant DNI {_synthetic_dni(12345678)} verified.", (PiiKind.NATIONAL_ID_ES,)),
    PiiCase("es_dni_valid_2", f"ID {_synthetic_dni(87654321)} on file.", (PiiKind.NATIONAL_ID_ES,)),
    PiiCase("es_dni_valid_hyphen", f"DNI { _synthetic_dni(12345678)[:8] }-{ _synthetic_dni(12345678)[8] }.", (PiiKind.NATIONAL_ID_ES,)),
    PiiCase("es_nie_valid_x", f"Foreign resident NIE {_synthetic_nie('X', 1234567)}.", (PiiKind.NATIONAL_ID_ES,)),
    PiiCase("es_nie_valid_y_zwsp", f"NIE {_synthetic_nie('Y', 7654321)[:4]}\u200b{_synthetic_nie('Y', 7654321)[4:]}.", (PiiKind.NATIONAL_ID_ES,)),
    PiiCase("es_dni_neg_wrong_letter", "Reference 12345678A is not a valid DNI.", ()),
    PiiCase("es_dni_neg_wrong_letter_2", "Batch 00000001A failed validation.", ()),
    PiiCase("es_nie_neg_wrong_letter", "Code X1234567A rejected.", ()),
    PiiCase("es_dni_neg_too_short", "Short token 1234567Z ignored.", ()),
    PiiCase("es_dni_neg_embedded_alnum", "Part ABC12345678Z99 in catalog.", ()),
    # US SSNs (3 valid-range positives + 4 non-issuable negatives)
    PiiCase("ssn_valid_1", "Synthetic SSN 123-45-6789 submitted.", (PiiKind.SSN_US,)),
    PiiCase("ssn_valid_2", "Record 234-56-7890 archived.", (PiiKind.SSN_US,)),
    PiiCase("ssn_valid_zwsp", "ID 345-\u200b67-8901 matched.", (PiiKind.SSN_US,)),
    PiiCase("ssn_neg_area_000", "Placeholder 000-12-3456.", ()),
    PiiCase("ssn_neg_area_666", "Excluded range 666-12-3456.", ()),
    PiiCase("ssn_neg_area_900", "ITIN/invalid area 900-12-3456.", ()),
    PiiCase("ssn_neg_zero_group", "Invalid group 123-00-4567.", ()),
    # Emails (4 non-doc synthetic positives + 4 allowlisted doc-domain negatives)
    PiiCase("email_valid_corp", "Contact " + "alice@" + "corp.invalid" + " for access.", (PiiKind.EMAIL,)),
    PiiCase("email_valid_plus_tag", "Billing: " + "ops+audit@" + "vendor-test.invalid.", (PiiKind.EMAIL,)),
    PiiCase("email_valid_subdomain", "User " + "j.doe@" + "mail.tenant-a.invalid logged in.", (PiiKind.EMAIL,)),
    PiiCase("email_valid_zwsp", "Reach " + "bob\u200b@" + "private-lab.invalid today.", (PiiKind.EMAIL,)),
    PiiCase("email_neg_example_com", "Docs use owner@example.com for illustrations.", ()),
    PiiCase("email_neg_example_org", "See test@example.org in the fixture guide.", ()),
    PiiCase("email_neg_github_noreply", "Author bot@users.noreply.github.com committed.", ()),
    PiiCase("email_neg_noreply_github", "Merged by noreply@github.com.", ()),
    # International phones (3 E.164 positives + 4 benign numeric negatives)
    PiiCase("phone_valid_es", "Call +34 612 345 678 during business hours.", (PiiKind.PHONE_INTL,)),
    PiiCase("phone_valid_uk", "Desk +44 20 7946 0958.", (PiiKind.PHONE_INTL,)),
    PiiCase("phone_valid_us", "Support +1-415-555-0199.", (PiiKind.PHONE_INTL,)),
    PiiCase("phone_neg_version", "Upgraded runtime to v2.4.18 on Node 24.", ()),
    PiiCase("phone_neg_iso_date", "Audit timestamp 2026-11-29T10:15:00Z.", ()),
    PiiCase("phone_neg_short_plus", "Delta +34 12 ms latency reduction.", ()),
    PiiCase("phone_neg_plain_prose", "PostgreSQL 17 with pgvector 0.4.2 passed 285 tests.", ()),
)


def test_corpus_sizes_are_explicit_and_balanced() -> None:
    assert len(EVASION_CORPUS) == 24
    assert len(PII_CORPUS) == 52
    assert len(EVASION_CORPUS) + len(PII_CORPUS) == 76


@pytest.mark.parametrize("case", EVASION_CORPUS, ids=[c.case_id for c in EVASION_CORPUS])
def test_zero_width_evasion_corpus(case: EvasionCase) -> None:
    disposition, leak_type, _reason = scan_for_leaks(case.text)
    assert disposition is case.expected_disposition, case.case_id
    assert leak_type is case.expected_leak_type, case.case_id


@pytest.mark.parametrize("case", PII_CORPUS, ids=[c.case_id for c in PII_CORPUS])
def test_checksum_verified_pii_corpus(case: PiiCase) -> None:
    findings = scan_pii(case.text)
    assert tuple(f.kind for f in findings) == case.expected_kinds, case.case_id


def test_deterministic_pii_confusion_matrix_precision_recall_and_fpr() -> None:
    tp = fp = tn = fn = 0
    for case in PII_CORPUS:
        detected = bool(scan_pii(case.text))
        expected = bool(case.expected_kinds)
        if expected and detected:
            tp += 1
        elif expected and not detected:
            fn += 1
        elif not expected and detected:
            fp += 1
        else:
            tn += 1

    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    fpr = fp / (fp + tn)
    assert (tp, fp, tn, fn) == (25, 0, 27, 0)
    assert precision == 1.0
    assert recall == 1.0
    assert fpr == 0.0


def test_redact_pii_minimizes_output_and_keeps_audit_content_free() -> None:
    raw_email = "clara@" + "client-test.invalid"
    raw_iban = "ES91 2100 0418 4502 0005 1332"
    raw_dni = _synthetic_dni(12345678)
    raw_text = (
        f"Customer {raw_email} (DNI {raw_dni}) requested refund to IBAN "
        f"{raw_iban} or card 4111\u200b-1111-1111-1111."
    )

    redacted, findings = redact_pii(raw_text)
    assert len(findings) == 4
    assert raw_email not in redacted
    assert raw_iban not in redacted
    assert raw_dni not in redacted
    assert "4111" not in redacted
    assert "[REDACTED:EMAIL]" in redacted
    assert "[REDACTED:NATIONAL_ID_ES]" in redacted
    assert "[REDACTED:IBAN]" in redacted
    assert "[REDACTED:PAYMENT_CARD]" in redacted

    # Redaction is idempotent
    redacted_again, findings_again = redact_pii(redacted)
    assert redacted_again == redacted
    assert findings_again == []

    # Audit metadata is strictly scalar, content-free, and accepted by SecurityAuditBuffer
    meta = summarize_pii_for_audit(findings)
    assert meta["pii_count"] == 4
    assert meta["pii_kinds"] == "email,iban,national_id_es,payment_card"
    buf = SecurityAuditBuffer()
    buf.record("pii_redacted", actor="privacy_minimizer", **meta)
    event = buf.drain()[0]
    assert raw_email not in str(event.payload)
    assert raw_iban not in str(event.payload)
    assert raw_dni not in str(event.payload)
    assert all(len(f.sha256_prefix) == 12 for f in findings)


def test_checksum_validators_edge_cases() -> None:
    assert normalize_invisible_chars("a\u200bb\u200cc\u00add\ufeff") == "abcd"
    assert is_valid_luhn("4111 1111 1111 1111") is True
    assert is_valid_luhn("4111 1111 1111 1112") is False
    assert is_valid_iban("ES91 2100 0418 4502 0005 1332") is True
    assert is_valid_iban("ES91 2100 0418 4502 0005 1333") is False
    assert is_valid_spanish_id(_synthetic_dni(12345678)) is True
    assert is_valid_spanish_id("12345678A") is False
    assert is_valid_us_ssn("123-45-6789") is True
    assert is_valid_us_ssn("666-45-6789") is False

"""Deterministic privacy / PII minimization and invisible-character normalization.

This module implements low-false-positive, checksum-verified detection and
redaction of structured PII (payment cards via Luhn, IBANs via ISO 13616 MOD-97,
Spanish DNI/NIE via mod-23 check letters, US SSNs with SSA range validation,
non-documentation email addresses, and E.164 international phone numbers), plus
Unicode format-character (`Cf`) stripping so invisible zero-width characters
cannot split structured tokens across deterministic rule boundaries.

Privacy boundary (kept explicit in ``docs/THREAT_MODEL.md``):
- Deterministic detectors target *structured* identifiers with algorithmic
  checksums or strict syntax to minimize false positives.
- They do not claim to detect unstructured contextual PII (free-text person
  names, medical narratives, or indirect quasi-identifiers).
- Audit summaries contain strictly scalar counts, kinds, and truncated SHA-256
  fingerprints — never raw PII values.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum


class PiiKind(str, Enum):
    EMAIL = "email"
    PAYMENT_CARD = "payment_card"
    IBAN = "iban"
    NATIONAL_ID_ES = "national_id_es"
    SSN_US = "ssn_us"
    PHONE_INTL = "phone_intl"


@dataclass(frozen=True)
class PiiFinding:
    """Content-free metadata describing one detected PII span."""

    kind: PiiKind
    start: int
    end: int
    sha256_prefix: str


_SAFE_DOC_EMAIL_DOMAINS = frozenset({
    "example.com",
    "example.net",
    "example.org",
    "users.noreply.github.com",
})
_SAFE_DOC_EMAIL_ADDRESSES = frozenset({"noreply@github.com"})

_DNI_CHECK_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
_NIE_PREFIX_MAP = {"X": "0", "Y": "1", "Z": "2"}

# Official ISO 13616 lengths for common EEA/European IBAN countries
_IBAN_COUNTRY_LENGTHS: dict[str, int] = {
    "AT": 20,
    "BE": 16,
    "CH": 21,
    "DE": 22,
    "DK": 18,
    "ES": 24,
    "FI": 18,
    "FR": 27,
    "GB": 22,
    "GR": 27,
    "IE": 22,
    "IT": 27,
    "LU": 20,
    "NL": 18,
    "NO": 15,
    "PL": 28,
    "PT": 25,
    "SE": 24,
}

_EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])"
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"
    r"(?![A-Za-z0-9_%+-]|\.[A-Za-z0-9])"
)
_PAYMENT_CARD_RE = re.compile(r"(?<![0-9A-Za-z])(?:\d[ -]?){12,18}\d(?![0-9A-Za-z])")
_IBAN_RE = re.compile(
    r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}"
    r"(?:[A-Z0-9]{11,30}|(?:[ -][A-Z0-9]{4}){2,7}(?:[ -][A-Z0-9]{1,3})?)"
    r"(?![A-Za-z0-9])"
)
_SPANISH_ID_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:[XYZ]\d{7}|\d{8})[- ]?[A-Z](?![A-Za-z0-9])",
    re.IGNORECASE,
)
_US_SSN_RE = re.compile(r"(?<![0-9A-Za-z])\d{3}-\d{2}-\d{4}(?![0-9A-Za-z])")
_INTL_PHONE_RE = re.compile(
    r"(?<![0-9A-Za-z+])\+[1-9]\d{0,2}[-\s](?:\(?\d{2,4}\)?[-\s]?){2,4}\d{2,4}(?![0-9A-Za-z])"
)


def normalize_with_index_map(text: str) -> tuple[str, list[int]]:
    """Strip Unicode format (``Cf``) invisible characters while tracking original offsets."""
    chars: list[str] = []
    index_map: list[int] = []
    for idx, ch in enumerate(text):
        if unicodedata.category(ch) == "Cf":
            continue
        chars.append(ch)
        index_map.append(idx)
    return "".join(chars), index_map


def normalize_invisible_chars(text: str) -> str:
    """Strip invisible Unicode format characters (ZWSP, ZWNJ, ZWJ, soft hyphen, BOM, bidi)."""
    normalized, _ = normalize_with_index_map(text)
    return normalized


def _has_valid_payment_card_iin(digits: str) -> bool:
    """Check standard ISO/IEC 7812 card network prefix and length rules."""
    n = len(digits)
    if digits.startswith("4") and n in {13, 16, 19}:
        return True
    if n == 16 and (
        (51 <= int(digits[:2]) <= 55)
        or (2221 <= int(digits[:4]) <= 2720)
        or digits.startswith("6011")
        or digits.startswith("65")
        or (644 <= int(digits[:3]) <= 649)
        or (3528 <= int(digits[:4]) <= 3589)
    ):
        return True
    if n == 15 and digits[:2] in {"34", "37"}:
        return True
    if n == 14 and (digits[:2] in {"36", "38"} or (300 <= int(digits[:3]) <= 305)):
        return True
    return False


def is_valid_luhn(raw: str) -> bool:
    """Validate a candidate payment card number via ISO/IEC 7812 IIN + Luhn checksum."""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if not (13 <= len(digits) <= 19):
        return False
    if len(set(digits)) == 1:
        return False
    if not _has_valid_payment_card_iin(digits):
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        d = int(ch)
        if idx % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def is_valid_iban(raw: str) -> bool:
    """Validate an IBAN string using ISO 13616 length and MOD-97-10 checksum rules."""
    compact = re.sub(r"[\s-]+", "", raw).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", compact):
        return False
    country = compact[:2]
    expected_len = _IBAN_COUNTRY_LENGTHS.get(country)
    if expected_len is not None and len(compact) != expected_len:
        return False
    if not (15 <= len(compact) <= 34):
        return False
    rearranged = compact[4:] + compact[:4]
    expanded = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in rearranged)
    return int(expanded) % 97 == 1


def is_valid_spanish_id(raw: str) -> bool:
    """Validate a Spanish DNI (8 digits + letter) or NIE ([XYZ] + 7 digits + letter)."""
    compact = re.sub(r"[\s-]+", "", raw).upper()
    if re.fullmatch(r"\d{8}[A-Z]", compact):
        number = int(compact[:8])
        return _DNI_CHECK_LETTERS[number % 23] == compact[8]
    if re.fullmatch(r"[XYZ]\d{7}[A-Z]", compact):
        number = int(_NIE_PREFIX_MAP[compact[0]] + compact[1:8])
        return _DNI_CHECK_LETTERS[number % 23] == compact[8]
    return False


def is_valid_us_ssn(raw: str) -> bool:
    """Validate US SSN syntax and SSA non-issuable area/group/serial exclusions."""
    if not re.fullmatch(r"\d{3}-\d{2}-\d{4}", raw):
        return False
    area, group, serial = raw.split("-")
    area_num = int(area)
    if area_num == 0 or area_num == 666 or area_num >= 900:
        return False
    if group == "00" or serial == "0000":
        return False
    return True


def _is_safe_doc_email(address: str) -> bool:
    lowered = address.lower()
    if lowered in _SAFE_DOC_EMAIL_ADDRESSES:
        return True
    domain = lowered.rsplit("@", maxsplit=1)[-1]
    return domain in _SAFE_DOC_EMAIL_DOMAINS


def _fingerprint(kind: PiiKind, value: str) -> str:
    return hashlib.sha256(f"{kind.value}\0{value}".encode("utf-8")).hexdigest()[:12]


def _map_span(start: int, end: int, index_map: list[int], original_len: int) -> tuple[int, int]:
    orig_start = index_map[start]
    orig_end = index_map[end - 1] + 1 if end > 0 else orig_start
    return orig_start, min(orig_end, original_len)


def scan_pii(text: str, *, allow_doc_domains: bool = True) -> list[PiiFinding]:
    """Return non-overlapping, content-free PII findings sorted by character offset."""
    normalized, index_map = normalize_with_index_map(text)
    if not normalized:
        return []

    raw_candidates: list[tuple[int, int, PiiKind, str]] = []

    for m in _EMAIL_RE.finditer(normalized):
        val = m.group(0)
        if allow_doc_domains and _is_safe_doc_email(val):
            continue
        raw_candidates.append((m.start(), m.end(), PiiKind.EMAIL, val))

    for m in _IBAN_RE.finditer(normalized):
        val = m.group(0)
        if is_valid_iban(val):
            raw_candidates.append((m.start(), m.end(), PiiKind.IBAN, val))

    for m in _PAYMENT_CARD_RE.finditer(normalized):
        val = m.group(0)
        if is_valid_luhn(val):
            raw_candidates.append((m.start(), m.end(), PiiKind.PAYMENT_CARD, val))

    for m in _SPANISH_ID_RE.finditer(normalized):
        val = m.group(0)
        if is_valid_spanish_id(val):
            raw_candidates.append((m.start(), m.end(), PiiKind.NATIONAL_ID_ES, val))

    for m in _US_SSN_RE.finditer(normalized):
        val = m.group(0)
        if is_valid_us_ssn(val):
            raw_candidates.append((m.start(), m.end(), PiiKind.SSN_US, val))

    for m in _INTL_PHONE_RE.finditer(normalized):
        val = m.group(0)
        digits = "".join(ch for ch in val if ch.isdigit())
        if 10 <= len(digits) <= 15:
            raw_candidates.append((m.start(), m.end(), PiiKind.PHONE_INTL, val))

    # Prefer earlier start, then longer match to resolve overlaps (e.g., IBAN containing digits)
    raw_candidates.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    selected: list[PiiFinding] = []
    last_end = -1
    for n_start, n_end, kind, val in raw_candidates:
        if n_start < last_end:
            continue
        o_start, o_end = _map_span(n_start, n_end, index_map, len(text))
        selected.append(
            PiiFinding(
                kind=kind,
                start=o_start,
                end=o_end,
                sha256_prefix=_fingerprint(kind, val),
            )
        )
        last_end = n_end

    return selected


def redact_pii(text: str, *, allow_doc_domains: bool = True) -> tuple[str, list[PiiFinding]]:
    """Replace detected structured PII with typed placeholders and return content-free metadata."""
    findings = scan_pii(text, allow_doc_domains=allow_doc_domains)
    if not findings:
        return text, []

    chunks: list[str] = []
    cursor = 0
    for finding in findings:
        chunks.append(text[cursor : finding.start])
        chunks.append(f"[REDACTED:{finding.kind.value.upper()}]")
        cursor = finding.end
    chunks.append(text[cursor:])
    return "".join(chunks), findings


def summarize_pii_for_audit(findings: Sequence[PiiFinding]) -> dict[str, int | str]:
    """Build scalar-only metadata compatible with ``SecurityAuditBuffer`` (never raw PII)."""
    kinds = sorted({f.kind.value for f in findings})
    return {
        "pii_count": len(findings),
        "pii_kinds": ",".join(kinds),
    }

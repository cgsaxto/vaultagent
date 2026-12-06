"""Tamper-evident SHA-256 / HMAC-SHA256 hash chaining for ``audit_log``.

Each audit entry commits to its canonicalized fields and the digest of the
preceding entry, starting from ``GENESIS_HASH`` (64 hex zeros):

    entry_hash = H(canonical_json({
        "v": 1,
        "seq": chain_seq,
        "prev_hash": prev_hash,
        "id": str(entry_id),
        "event_type": event_type,
        "actor": actor,
        "payload": payload,
        "created_at": utc_iso8601_microseconds,
    }))

Security boundary (kept explicit in ``docs/THREAT_MODEL.md``):
- Plain SHA-256 chaining detects post-hoc modification, deletion, insertion, or
  reordering of audit rows when verified against an anchor or sequence tip.
- Against an adversary with full database write privileges who rewrites every
  subsequent row from a modified point onward, integrity requires either an
  external append-only checkpoint/tip anchor or supplying an out-of-band
  ``hmac_key`` (HMAC-SHA256) outside the database trust domain.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from vaultagent.db.models import AuditLog

CHAIN_VERSION = 1
GENESIS_HASH = "0" * 64
# Signed 64-bit key used with PostgreSQL pg_advisory_xact_lock() to serialize
# concurrent audit chain appends inside a transaction without table-wide locks.
AUDIT_CHAIN_ADVISORY_LOCK_KEY = 6215342514862211396


@dataclass(frozen=True)
class AuditChainRecord:
    """Normalized view of one audit entry for forensic hash-chain verification."""

    entry_id: str
    event_type: str
    actor: str
    payload: Mapping[str, Any]
    created_at: datetime | str | None
    chain_seq: int | None
    prev_hash: str | None
    entry_hash: str | None

    @classmethod
    def from_audit_log(cls, row: AuditLog) -> AuditChainRecord:
        return cls(
            entry_id=str(row.id),
            event_type=row.event_type,
            actor=row.actor,
            payload=dict(row.payload or {}),
            created_at=row.created_at,
            chain_seq=row.chain_seq,
            prev_hash=row.prev_hash,
            entry_hash=row.entry_hash,
        )

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> AuditChainRecord:
        raw_seq = data.get("chain_seq")
        return cls(
            entry_id=str(data["id"]),
            event_type=str(data["event_type"]),
            actor=str(data["actor"]),
            payload=dict(data.get("payload") or {}),
            created_at=data.get("created_at"),
            chain_seq=int(raw_seq) if raw_seq is not None else None,
            prev_hash=str(data["prev_hash"]) if data.get("prev_hash") is not None else None,
            entry_hash=str(data["entry_hash"]) if data.get("entry_hash") is not None else None,
        )


@dataclass(frozen=True)
class ChainBreak:
    """Pinpoints the first forensic integrity violation discovered in a chain."""

    index: int
    entry_id: str
    reason: str
    expected: str | None = None
    actual: str | None = None


@dataclass(frozen=True)
class ChainVerificationResult:
    """Structured outcome of ``verify_audit_chain``."""

    ok: bool
    checked_count: int
    first_break: ChainBreak | None = None
    tip_seq: int | None = None
    tip_hash: str | None = None


def normalize_utc_iso(value: datetime | str) -> str:
    """Normalize a timestamp to canonical UTC ISO-8601 with microsecond precision."""
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        parsed = value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)
    return parsed.isoformat(timespec="microseconds")


def canonical_audit_bytes(
    *,
    entry_id: str,
    event_type: str,
    actor: str,
    payload: Mapping[str, Any],
    created_at: datetime | str,
    prev_hash: str,
    chain_seq: int,
    chain_version: int = CHAIN_VERSION,
) -> bytes:
    """Serialize audit-entry fields into canonical UTF-8 JSON bytes."""
    canonical_obj = {
        "v": chain_version,
        "seq": chain_seq,
        "prev_hash": prev_hash,
        "id": str(entry_id),
        "event_type": event_type,
        "actor": actor,
        "payload": payload,
        "created_at": normalize_utc_iso(created_at),
    }
    return json.dumps(
        canonical_obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def compute_entry_hash(
    *,
    entry_id: str,
    event_type: str,
    actor: str,
    payload: Mapping[str, Any],
    created_at: datetime | str,
    prev_hash: str,
    chain_seq: int,
    hmac_key: bytes | None = None,
    chain_version: int = CHAIN_VERSION,
) -> str:
    """Compute a 64-character lowercase SHA-256 or HMAC-SHA256 hex digest."""
    raw = canonical_audit_bytes(
        entry_id=entry_id,
        event_type=event_type,
        actor=actor,
        payload=payload,
        created_at=created_at,
        prev_hash=prev_hash,
        chain_seq=chain_seq,
        chain_version=chain_version,
    )
    if hmac_key is not None:
        return hmac.new(hmac_key, raw, hashlib.sha256).hexdigest()
    return hashlib.sha256(raw).hexdigest()


def stamp_audit_row(
    row: AuditLog,
    *,
    prev_hash: str,
    chain_seq: int,
    recorded_at: datetime | None = None,
    hmac_key: bytes | None = None,
) -> AuditLog:
    """Stamp ``created_at``, ``chain_seq``, ``prev_hash``, and ``entry_hash`` on ``row``."""
    ts = row.created_at or recorded_at or datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)
    row.created_at = ts
    row.chain_seq = chain_seq
    row.prev_hash = prev_hash
    row.entry_hash = compute_entry_hash(
        entry_id=str(row.id),
        event_type=row.event_type,
        actor=row.actor,
        payload=dict(row.payload or {}),
        created_at=ts,
        prev_hash=prev_hash,
        chain_seq=chain_seq,
        hmac_key=hmac_key,
    )
    return row


def chain_audit_rows(
    rows: Sequence[AuditLog],
    *,
    start_prev_hash: str = GENESIS_HASH,
    start_seq: int = 1,
    recorded_at: datetime | None = None,
    hmac_key: bytes | None = None,
) -> list[AuditLog]:
    """Chain a sequence of ``AuditLog`` rows in order and return them."""
    prev_hash = start_prev_hash
    seq = start_seq
    stamped: list[AuditLog] = []
    for row in rows:
        stamp_audit_row(
            row,
            prev_hash=prev_hash,
            chain_seq=seq,
            recorded_at=recorded_at,
            hmac_key=hmac_key,
        )
        assert row.entry_hash is not None
        prev_hash = row.entry_hash
        seq += 1
        stamped.append(row)
    return stamped


def _latest_in_memory_tip(candidates: Sequence[Any]) -> tuple[int, str] | None:
    best_seq = -1
    best_hash: str | None = None
    for obj in candidates:
        if (
            type(obj).__name__ == "AuditLog"
            and getattr(obj, "chain_seq", None) is not None
            and getattr(obj, "entry_hash", None) is not None
            and obj.chain_seq > best_seq
        ):
            best_seq = int(obj.chain_seq)
            best_hash = str(obj.entry_hash)
    if best_hash is None:
        return None
    return best_seq, best_hash


async def append_chained_audit_logs(
    session: Any,
    rows: Sequence[AuditLog],
    *,
    hmac_key: bytes | None = None,
) -> list[AuditLog]:
    """Chain ``rows`` onto the current audit-log tip and stage them on ``session``.

    On a live PostgreSQL ``AsyncSession``, this acquires a transaction-scoped
    advisory lock before reading the latest chained row so concurrent writers
    cannot fork ``chain_seq``.  On mock sessions used by offline unit tests,
    rows are chained locally from any previously staged ``AuditLog`` objects
    without invoking ``session.execute``.
    """
    if not rows:
        return []

    from sqlalchemy import desc, select, text
    from sqlalchemy.ext.asyncio import AsyncSession

    from vaultagent.db.models import AuditLog as AuditLogModel

    prev_seq = 0
    prev_hash = GENESIS_HASH

    if isinstance(session, AsyncSession):
        bind = getattr(session, "bind", None)
        dialect_name = getattr(getattr(bind, "dialect", None), "name", None)
        if dialect_name == "postgresql":
            await session.execute(
                text("SELECT pg_advisory_xact_lock(:lock_key)"),
                {"lock_key": AUDIT_CHAIN_ADVISORY_LOCK_KEY},
            )
        tip_in_tx = _latest_in_memory_tip(list(session.new))
        if tip_in_tx is not None:
            prev_seq, prev_hash = tip_in_tx
        else:
            stmt = (
                select(AuditLogModel.chain_seq, AuditLogModel.entry_hash)
                .where(AuditLogModel.chain_seq.is_not(None))
                .where(AuditLogModel.entry_hash.is_not(None))
                .order_by(desc(AuditLogModel.chain_seq))
                .limit(1)
            )
            result = await session.execute(stmt)
            tip_row = result.first()
            if tip_row is not None and tip_row[0] is not None and tip_row[1] is not None:
                prev_seq = int(tip_row[0])
                prev_hash = str(tip_row[1])
    else:
        tip_mock = _latest_in_memory_tip(list(getattr(session, "added_objects", ())))
        if tip_mock is not None:
            prev_seq, prev_hash = tip_mock

    stamped = chain_audit_rows(
        rows,
        start_prev_hash=prev_hash,
        start_seq=prev_seq + 1,
        hmac_key=hmac_key,
    )
    for row in stamped:
        session.add(row)
    return stamped


def verify_audit_chain(
    entries: Sequence[AuditLog | AuditChainRecord | Mapping[str, Any]],
    *,
    expected_genesis: str = GENESIS_HASH,
    expected_start_seq: int = 1,
    hmac_key: bytes | None = None,
) -> ChainVerificationResult:
    """Verify sequence continuity, link hashes, and content digests across ``entries``."""
    expected_prev = expected_genesis
    expected_seq = expected_start_seq
    last_seq: int | None = None
    last_hash: str | None = None

    for idx, raw in enumerate(entries):
        if isinstance(raw, AuditChainRecord):
            record = raw
        elif isinstance(raw, Mapping):
            record = AuditChainRecord.from_mapping(raw)
        else:
            record = AuditChainRecord.from_audit_log(raw)

        if (
            record.chain_seq is None
            or record.prev_hash is None
            or record.entry_hash is None
            or record.created_at is None
        ):
            return ChainVerificationResult(
                ok=False,
                checked_count=idx,
                first_break=ChainBreak(
                    index=idx,
                    entry_id=record.entry_id,
                    reason="missing_hash_metadata",
                ),
                tip_seq=last_seq,
                tip_hash=last_hash,
            )

        if record.chain_seq != expected_seq:
            return ChainVerificationResult(
                ok=False,
                checked_count=idx,
                first_break=ChainBreak(
                    index=idx,
                    entry_id=record.entry_id,
                    reason="seq_gap",
                    expected=str(expected_seq),
                    actual=str(record.chain_seq),
                ),
                tip_seq=last_seq,
                tip_hash=last_hash,
            )

        if not hmac.compare_digest(record.prev_hash, expected_prev):
            reason = "genesis_mismatch" if idx == 0 else "prev_hash_mismatch"
            return ChainVerificationResult(
                ok=False,
                checked_count=idx,
                first_break=ChainBreak(
                    index=idx,
                    entry_id=record.entry_id,
                    reason=reason,
                    expected=expected_prev,
                    actual=record.prev_hash,
                ),
                tip_seq=last_seq,
                tip_hash=last_hash,
            )

        recomputed = compute_entry_hash(
            entry_id=record.entry_id,
            event_type=record.event_type,
            actor=record.actor,
            payload=record.payload,
            created_at=record.created_at,
            prev_hash=record.prev_hash,
            chain_seq=record.chain_seq,
            hmac_key=hmac_key,
        )
        if not hmac.compare_digest(record.entry_hash, recomputed):
            return ChainVerificationResult(
                ok=False,
                checked_count=idx,
                first_break=ChainBreak(
                    index=idx,
                    entry_id=record.entry_id,
                    reason="entry_hash_mismatch",
                    expected=recomputed,
                    actual=record.entry_hash,
                ),
                tip_seq=last_seq,
                tip_hash=last_hash,
            )

        expected_prev = record.entry_hash
        last_seq = record.chain_seq
        last_hash = record.entry_hash
        expected_seq += 1

    return ChainVerificationResult(
        ok=True,
        checked_count=len(entries),
        first_break=None,
        tip_seq=last_seq,
        tip_hash=last_hash,
    )


def load_audit_records_from_file(path: Path) -> list[AuditChainRecord]:
    """Load exported audit entries from a JSON array or JSON Lines (`.jsonl`) file."""
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    if raw.startswith("["):
        items = json.loads(raw)
        if not isinstance(items, list):
            raise ValueError("JSON audit export must contain a list of objects")
        return [AuditChainRecord.from_mapping(item) for item in items]
    return [
        AuditChainRecord.from_mapping(json.loads(line))
        for line in raw.splitlines()
        if line.strip()
    ]


def verify_audit_log_file(
    path: Path,
    *,
    expected_genesis: str = GENESIS_HASH,
    expected_start_seq: int = 1,
    hmac_key: bytes | None = None,
) -> ChainVerificationResult:
    """Offline forensic verifier for an exported JSON/JSONL audit log."""
    records = load_audit_records_from_file(path)
    return verify_audit_chain(
        records,
        expected_genesis=expected_genesis,
        expected_start_seq=expected_start_seq,
        hmac_key=hmac_key,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify VaultAgent SHA-256 / HMAC-SHA256 hash-chained audit logs offline.",
    )
    parser.add_argument(
        "--file",
        type=Path,
        required=True,
        help="Path to exported JSON array or JSONL audit_log entries.",
    )
    parser.add_argument(
        "--expected-genesis",
        default=GENESIS_HASH,
        help="Expected prev_hash of the first entry (default: 64 zeros).",
    )
    parser.add_argument(
        "--start-seq",
        type=int,
        default=1,
        help="Expected chain_seq of the first entry (default: 1).",
    )
    parser.add_argument(
        "--hmac-key-env",
        default=None,
        help="Optional environment variable holding the UTF-8 HMAC-SHA256 verification key.",
    )
    args = parser.parse_args(argv)

    hmac_key: bytes | None = None
    if args.hmac_key_env:
        env_val = os.environ.get(args.hmac_key_env)
        if not env_val:
            print(f"error: env var {args.hmac_key_env} is unset or empty", file=sys.stderr)
            return 2
        hmac_key = env_val.encode("utf-8")

    result = verify_audit_log_file(
        args.file,
        expected_genesis=args.expected_genesis,
        expected_start_seq=args.start_seq,
        hmac_key=hmac_key,
    )
    if result.ok:
        print(
            f"OK: verified {result.checked_count} chained audit entries "
            f"(tip_seq={result.tip_seq}, tip_hash={result.tip_hash})"
        )
        return 0
    assert result.first_break is not None
    fb = result.first_break
    print(
        f"FAIL: chain broken at index={fb.index} id={fb.entry_id} "
        f"reason={fb.reason} expected={fb.expected} actual={fb.actual}",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

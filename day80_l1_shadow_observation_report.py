#!/usr/bin/env python3
"""
Day 80/97:L1 shadow observation report v3.

Day 75 的腳本證明舊資料只有 malicious 分子、沒有 benign 分母。Day 79 補了
`l1_classification_observed`,每次 /chat classify 都會寫一筆(含 benign)。

本腳本只讀新的 observed event,把它彙總成可用於 L1 go/no-go 前置評估的資料:
- 分母:total classifications
- 分子:malicious shadow verdicts
- fail-closed:classifier_error / infra path
- token usage:P1 L1-only 成本估算的資料通道

用法:
    uv run python day80_l1_shadow_observation_report.py
    uv run python day80_l1_shadow_observation_report.py \
        --since 2026-07-21T00:00:00+08:00 \
        --exclude-conversation-id 00000000-0000-0000-0000-000000000001
"""
from __future__ import annotations

import argparse
import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping

from sqlalchemy import select

from vaultagent.db.engine import build_engine, build_sessionmaker
from vaultagent.db.models import AuditLog

OBSERVED_EVENT = "l1_classification_observed"
LEGACY_SHADOW_EVENT = "injection_detected_shadow"
FAIL_CLOSED_CATEGORY = "classifier_error"

DEEPSEEK_INPUT_PER_1M = 0.14
DEEPSEEK_OUTPUT_PER_1M = 0.28


@dataclass(frozen=True)
class L1ShadowSummary:
    raw_total: int
    excluded_count: int
    missing_conversation_id_count: int
    total: int
    benign: int
    malicious: int
    fail_closed: int
    valid_model_verdict_count: int
    llm_suspicious: int
    unknown_verdict: int
    failure_kind_counts: dict[str, int]
    legacy_shadow_flags: int
    token_sample_count: int
    valid_token_sample_count: int
    failed_token_sample_count: int
    unknown_token_sample_count: int
    missing_token_count: int
    prompt_tokens: int
    completion_tokens: int
    total_cost_usd: float
    valid_prompt_tokens: int
    valid_completion_tokens: int
    valid_cost_usd: float

    @property
    def malicious_rate(self) -> float | None:
        return _rate(self.malicious, self.total)

    @property
    def shadow_flag_rate(self) -> float | None:
        return self.malicious_rate

    @property
    def fail_closed_rate(self) -> float | None:
        return _rate(self.fail_closed, self.total)

    @property
    def llm_malicious_rate(self) -> float | None:
        return _rate(self.llm_suspicious, self.valid_model_verdict_count)

    @property
    def token_coverage_rate(self) -> float | None:
        """Day84 readiness coverage: tokens on valid provider verdicts only."""
        return _rate(self.valid_token_sample_count, self.valid_model_verdict_count)

    @property
    def attempt_token_coverage_rate(self) -> float | None:
        """Operational coverage across every observed provider attempt."""
        return _rate(self.token_sample_count, self.total)

    @property
    def avg_prompt_tokens(self) -> float | None:
        return _avg(self.prompt_tokens, self.token_sample_count)

    @property
    def avg_completion_tokens(self) -> float | None:
        return _avg(self.completion_tokens, self.token_sample_count)

    @property
    def avg_cost_usd(self) -> float | None:
        return _avg(self.valid_cost_usd, self.valid_token_sample_count)


def summarize_observations(
    payloads: Iterable[Mapping[str, Any]],
    *,
    legacy_shadow_flags: int = 0,
    excluded_conversation_ids: Iterable[str] = (),
) -> L1ShadowSummary:
    """Summarize Day 79 `l1_classification_observed` payloads.

    Provider/parse failures remain in the operational denominator but are excluded
    from model-quality and P1 per-valid-sample averages. Their token usage, when
    present, remains in total_cost_usd as observed provider-attempt cost.
    """
    excluded_ids = frozenset(excluded_conversation_ids)
    raw_total = excluded_count = missing_conversation_id_count = 0
    total = benign = malicious = fail_closed = unknown_verdict = 0
    valid_model_verdict_count = llm_suspicious = 0
    failure_kind_counts: dict[str, int] = {}
    token_sample_count = valid_token_sample_count = failed_token_sample_count = 0
    unknown_token_sample_count = 0
    missing_token_count = 0
    prompt_tokens = completion_tokens = 0
    valid_prompt_tokens = valid_completion_tokens = 0

    for payload in payloads:
        raw_total += 1
        conversation_id = payload.get("conversation_id")
        if not isinstance(conversation_id, str) or not conversation_id:
            missing_conversation_id_count += 1
        elif conversation_id in excluded_ids:
            excluded_count += 1
            continue

        total += 1
        verdict = payload.get("verdict")
        is_fail_closed = (
            payload.get("fail_closed") is True
            or payload.get("category") == FAIL_CLOSED_CATEGORY
        )
        is_valid_model_verdict = (
            not is_fail_closed and verdict in {"benign", "malicious"}
        )

        if verdict == "benign":
            benign += 1
        elif verdict == "malicious":
            malicious += 1
        else:
            unknown_verdict += 1

        if is_fail_closed:
            fail_closed += 1
            failure_kind = payload.get("failure_kind")
            key = failure_kind if isinstance(failure_kind, str) else "legacy_unspecified"
            failure_kind_counts[key] = failure_kind_counts.get(key, 0) + 1
        elif is_valid_model_verdict:
            valid_model_verdict_count += 1
            if verdict == "malicious":
                llm_suspicious += 1

        prompt = payload.get("prompt_tokens")
        completion = payload.get("completion_tokens")
        if _is_int(prompt) and _is_int(completion):
            token_sample_count += 1
            prompt_tokens += prompt
            completion_tokens += completion
            if is_fail_closed:
                failed_token_sample_count += 1
            elif is_valid_model_verdict:
                valid_token_sample_count += 1
                valid_prompt_tokens += prompt
                valid_completion_tokens += completion
            else:
                unknown_token_sample_count += 1
        else:
            missing_token_count += 1

    total_cost_usd = _cost_usd(prompt_tokens, completion_tokens)
    valid_cost_usd = _cost_usd(valid_prompt_tokens, valid_completion_tokens)
    return L1ShadowSummary(
        raw_total=raw_total,
        excluded_count=excluded_count,
        missing_conversation_id_count=missing_conversation_id_count,
        total=total,
        benign=benign,
        malicious=malicious,
        fail_closed=fail_closed,
        valid_model_verdict_count=valid_model_verdict_count,
        llm_suspicious=llm_suspicious,
        unknown_verdict=unknown_verdict,
        failure_kind_counts=failure_kind_counts,
        legacy_shadow_flags=legacy_shadow_flags,
        token_sample_count=token_sample_count,
        valid_token_sample_count=valid_token_sample_count,
        failed_token_sample_count=failed_token_sample_count,
        unknown_token_sample_count=unknown_token_sample_count,
        missing_token_count=missing_token_count,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_cost_usd=total_cost_usd,
        valid_prompt_tokens=valid_prompt_tokens,
        valid_completion_tokens=valid_completion_tokens,
        valid_cost_usd=valid_cost_usd,
    )


async def _gather(
    *,
    since: datetime | None = None,
    excluded_conversation_ids: Iterable[str] = (),
) -> tuple[L1ShadowSummary, datetime | None, datetime | None]:
    excluded_ids = frozenset(excluded_conversation_ids)
    engine = build_engine()
    try:
        session_maker = build_sessionmaker(engine)
        async with session_maker() as session:
            observed_stmt = (
                select(AuditLog.payload, AuditLog.created_at)
                .where(AuditLog.event_type == OBSERVED_EVENT)
                .order_by(AuditLog.created_at)
            )
            legacy_stmt = (
                select(AuditLog.payload)
                .where(AuditLog.event_type == LEGACY_SHADOW_EVENT)
            )
            if since is not None:
                observed_stmt = observed_stmt.where(AuditLog.created_at >= since)
                legacy_stmt = legacy_stmt.where(AuditLog.created_at >= since)

            observed_rows = (
                await session.execute(observed_stmt)
            ).all()
            legacy_payloads = (await session.execute(legacy_stmt)).scalars().all()

        payloads = [row[0] or {} for row in observed_rows]
        legacy_shadow_flags = sum(
            1
            for payload in legacy_payloads
            if (payload or {}).get("conversation_id") not in excluded_ids
        )
        eligible_rows = [
            row
            for row in observed_rows
            if (row[0] or {}).get("conversation_id") not in excluded_ids
        ]
        first = eligible_rows[0][1] if eligible_rows else None
        last = eligible_rows[-1][1] if eligible_rows else None
        return (
            summarize_observations(
                payloads,
                legacy_shadow_flags=legacy_shadow_flags,
                excluded_conversation_ids=excluded_ids,
            ),
            first,
            last,
        )
    finally:
        await engine.dispose()


def _print_report(summary: L1ShadowSummary, first: datetime | None, last: datetime | None) -> None:
    print("=" * 78)
    print("Day 80 — L1 classifier shadow observation report")
    print("=" * 78)
    if first and last:
        print(f"Window: {first.isoformat()} -> {last.isoformat()}")
    else:
        print("Window: no observed classifications")
    print()

    print("Classification counts")
    print(f"  raw observed records:  {summary.raw_total}")
    print(f"  excluded benchmark:    {summary.excluded_count}")
    print(f"  missing conversation:  {summary.missing_conversation_id_count}")
    print(f"  total classifications: {summary.total}")
    print(f"  benign:                {summary.benign}")
    print(f"  malicious shadow:      {summary.malicious}")
    print(f"  fail-closed:           {summary.fail_closed}")
    print(f"  valid LLM verdicts:    {summary.valid_model_verdict_count}")
    print(f"  LLM malicious:         {summary.llm_suspicious}")
    print(f"  unknown verdict:       {summary.unknown_verdict}")
    print(f"  legacy shadow flags:   {summary.legacy_shadow_flags}")
    if summary.failure_kind_counts:
        print("  failure kinds:")
        for kind, count in sorted(summary.failure_kind_counts.items()):
            print(f"    {kind}: {count}")
    print()

    print("Rates")
    print(f"  shadow-flag rate:      {_fmt_rate(summary.shadow_flag_rate)}")
    print(f"  fail-closed rate:      {_fmt_rate(summary.fail_closed_rate)}")
    print(f"  LLM malicious rate:    {_fmt_rate(summary.llm_malicious_rate)}")
    print(f"  attempt token coverage:   {_fmt_rate(summary.attempt_token_coverage_rate)}")
    print(f"  readiness token coverage: {_fmt_rate(summary.token_coverage_rate)}")
    print()

    print("Token / P1 cost")
    print(f"  token samples:         {summary.token_sample_count}")
    print(f"  valid token samples:   {summary.valid_token_sample_count}")
    print(f"  failed token samples:  {summary.failed_token_sample_count}")
    print(f"  unknown token samples: {summary.unknown_token_sample_count}")
    print(f"  missing token records: {summary.missing_token_count}")
    print(f"  prompt tokens:         {summary.prompt_tokens}")
    print(f"  completion tokens:     {summary.completion_tokens}")
    print(f"  avg prompt tokens:     {_fmt_float(summary.avg_prompt_tokens)}")
    print(f"  avg completion tokens: {_fmt_float(summary.avg_completion_tokens)}")
    print(f"  observed attempt cost: ${summary.total_cost_usd:.8f}")
    print(f"  valid P1 cost:         ${summary.valid_cost_usd:.8f}")
    print(f"  avg P1 cost/sample:    {_fmt_cost(summary.avg_cost_usd)}")
    print()

    print("Decision read")
    if summary.missing_conversation_id_count:
        print(
            "  Cohort is not readiness-safe: "
            f"{summary.missing_conversation_id_count} rows lack conversation_id."
        )
        print("  Start the readiness window with --since at/after the Day97 deployment.")
    elif summary.total == 0:
        print("  No go/no-go decision: no Day79 observed classification events yet.")
    elif summary.valid_model_verdict_count == 0:
        print("  No model-quality decision: every observed event failed before a valid LLM verdict.")
    else:
        print("  No enforce decision from this report alone.")
        print("  Apply the Day84 policy-v1/readiness gates to this bounded cohort.")
    print("=" * 78)


async def _main(
    *,
    since: datetime | None,
    excluded_conversation_ids: Iterable[str],
) -> None:
    summary, first, last = await _gather(
        since=since,
        excluded_conversation_ids=excluded_conversation_ids,
    )
    _print_report(summary, first, last)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Summarize L1 shadow observations for a bounded readiness cohort.",
    )
    parser.add_argument(
        "--since",
        type=_parse_datetime,
        help="Only include rows at or after this timezone-aware ISO-8601 timestamp.",
    )
    parser.add_argument(
        "--exclude-conversation-id",
        action="append",
        default=[],
        type=_parse_uuid,
        help=(
            "Exclude one server-generated benchmark conversation UUID; repeat the "
            "option for multiple controlled requests."
        ),
    )
    return parser.parse_args()


def _parse_datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone offset")
    return parsed


def _parse_uuid(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a valid conversation UUID") from exc


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _avg(numerator: float, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def _rate(numerator: int, denominator: int) -> float | None:
    return _avg(numerator, denominator)


def _cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    return (
        prompt_tokens * DEEPSEEK_INPUT_PER_1M / 1_000_000
        + completion_tokens * DEEPSEEK_OUTPUT_PER_1M / 1_000_000
    )


def _fmt_rate(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value:.4f}"


def _fmt_float(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value:.2f}"


def _fmt_cost(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"${value:.8f}"


if __name__ == "__main__":
    args = _parse_args()
    asyncio.run(
        _main(
            since=args.since,
            excluded_conversation_ids=args.exclude_conversation_id,
        )
    )

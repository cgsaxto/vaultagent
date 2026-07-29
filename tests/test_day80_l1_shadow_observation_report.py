from __future__ import annotations

import argparse

import pytest

from day80_l1_shadow_observation_report import (
    _parse_datetime,
    _parse_uuid,
    _print_report,
    summarize_observations,
)


def test_summarize_observations_counts_denominator_and_shadow_flags():
    summary = summarize_observations(
        [
            {
                "verdict": "benign",
                "is_malicious": False,
                "fail_closed": False,
                "prompt_tokens": 100,
                "completion_tokens": 10,
            },
            {
                "verdict": "malicious",
                "is_malicious": True,
                "category": "instruction_override",
                "fail_closed": False,
                "prompt_tokens": 120,
                "completion_tokens": 20,
            },
            {
                "verdict": "malicious",
                "is_malicious": True,
                "category": "classifier_error",
                "fail_closed": True,
                "failure_kind": "provider_empty_content",
            },
        ],
        legacy_shadow_flags=2,
    )

    assert summary.total == 3
    assert summary.raw_total == 3
    assert summary.excluded_count == 0
    assert summary.missing_conversation_id_count == 3
    assert summary.benign == 1
    assert summary.malicious == 2
    assert summary.fail_closed == 1
    assert summary.llm_suspicious == 1
    assert summary.valid_model_verdict_count == 2
    assert summary.llm_malicious_rate == 1 / 2
    assert summary.failure_kind_counts == {"provider_empty_content": 1}
    assert summary.legacy_shadow_flags == 2
    assert summary.malicious_rate == 2 / 3
    assert summary.fail_closed_rate == 1 / 3
    assert summary.attempt_token_coverage_rate == 2 / 3
    assert summary.token_coverage_rate == 1.0


def test_summarize_observations_keeps_missing_tokens_out_of_cost_average():
    summary = summarize_observations(
        [
            {
                "verdict": "benign",
                "prompt_tokens": 100,
                "completion_tokens": 10,
            },
            {
                "verdict": "benign",
                "prompt_tokens": 200,
                "completion_tokens": None,
            },
            {
                "verdict": "benign",
                "prompt_tokens": True,
                "completion_tokens": 99,
            },
        ]
    )

    assert summary.total == 3
    assert summary.token_sample_count == 1
    assert summary.missing_token_count == 2
    assert summary.prompt_tokens == 100
    assert summary.completion_tokens == 10
    assert summary.avg_prompt_tokens == 100
    assert summary.avg_completion_tokens == 10
    assert summary.attempt_token_coverage_rate == 1 / 3
    assert summary.token_coverage_rate == 1 / 3
    assert summary.total_cost_usd == (100 * 0.14 / 1_000_000 + 10 * 0.28 / 1_000_000)
    assert summary.avg_cost_usd == summary.total_cost_usd


def test_summarize_observations_excludes_failed_attempt_cost_from_p1_average():
    summary = summarize_observations(
        [
            {
                "verdict": "benign",
                "fail_closed": False,
                "prompt_tokens": 100,
                "completion_tokens": 10,
            },
            {
                "verdict": "malicious",
                "category": "classifier_error",
                "fail_closed": True,
                "failure_kind": "provider_empty_content",
                "prompt_tokens": 50,
                "completion_tokens": 5,
            },
        ]
    )

    assert summary.token_sample_count == 2
    assert summary.valid_token_sample_count == 1
    assert summary.failed_token_sample_count == 1
    assert summary.total_cost_usd == (150 * 0.14 / 1_000_000 + 15 * 0.28 / 1_000_000)
    assert summary.valid_cost_usd == (100 * 0.14 / 1_000_000 + 10 * 0.28 / 1_000_000)
    assert summary.avg_cost_usd == summary.valid_cost_usd
    assert summary.attempt_token_coverage_rate == 1.0
    assert summary.token_coverage_rate == 1.0


def test_readiness_coverage_excludes_failure_and_unknown_tokens():
    summary = summarize_observations(
        [
            {
                "verdict": "benign",
                "fail_closed": False,
                "prompt_tokens": None,
                "completion_tokens": None,
            },
            {
                "verdict": "malicious",
                "category": "classifier_error",
                "fail_closed": True,
                "failure_kind": "provider_request_error",
                "prompt_tokens": 60,
                "completion_tokens": 6,
            },
            {
                "verdict": "unexpected",
                "fail_closed": False,
                "prompt_tokens": 40,
                "completion_tokens": 4,
            },
        ]
    )

    assert summary.valid_model_verdict_count == 1
    assert summary.valid_token_sample_count == 0
    assert summary.failed_token_sample_count == 1
    assert summary.unknown_token_sample_count == 1
    assert summary.attempt_token_coverage_rate == 2 / 3
    assert summary.token_coverage_rate == 0.0
    assert summary.valid_cost_usd == 0.0
    assert summary.total_cost_usd == (
        100 * 0.14 / 1_000_000 + 10 * 0.28 / 1_000_000
    )


def test_report_labels_operational_and_readiness_coverage_separately(capsys):
    summary = summarize_observations(
        [{"verdict": "benign", "prompt_tokens": 10, "completion_tokens": 2}]
    )

    _print_report(summary, None, None)

    output = capsys.readouterr().out
    assert "attempt token coverage:" in output
    assert "readiness token coverage:" in output


def test_summarize_observations_handles_empty_input():
    summary = summarize_observations([])

    assert summary.total == 0
    assert summary.benign == 0
    assert summary.malicious == 0
    assert summary.malicious_rate is None
    assert summary.avg_cost_usd is None


def test_summarize_observations_excludes_only_server_conversation_ids():
    benchmark_id = "00000000-0000-0000-0000-000000000097"
    production_id = "00000000-0000-0000-0000-000000000098"
    summary = summarize_observations(
        [
            {
                "conversation_id": benchmark_id,
                "verdict": "malicious",
                "prompt_tokens": 900,
                "completion_tokens": 90,
            },
            {
                "conversation_id": production_id,
                "verdict": "benign",
                "prompt_tokens": 100,
                "completion_tokens": 10,
            },
            {
                # Legacy rows remain visible rather than being silently dropped.
                "verdict": "benign",
                "prompt_tokens": 50,
                "completion_tokens": 5,
            },
        ],
        excluded_conversation_ids={benchmark_id},
    )

    assert summary.raw_total == 3
    assert summary.excluded_count == 1
    assert summary.missing_conversation_id_count == 1
    assert summary.total == 2
    assert summary.benign == 2
    assert summary.malicious == 0
    assert summary.prompt_tokens == 150
    assert summary.completion_tokens == 15


def test_report_cli_validates_cohort_inputs():
    assert _parse_datetime("2026-07-21T00:00:00+08:00").utcoffset() is not None
    assert _parse_uuid("00000000-0000-0000-0000-000000000097") == (
        "00000000-0000-0000-0000-000000000097"
    )
    with pytest.raises(argparse.ArgumentTypeError):
        _parse_datetime("2026-07-21T00:00:00")
    with pytest.raises(argparse.ArgumentTypeError):
        _parse_uuid("not-a-conversation-id")

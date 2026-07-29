# Test Suite Overview

VaultAgent tests are organized in three layers, runnable with three commands.

---

## Three Entry Points

### 1. Offline suite — CI default, zero cost

```bash
pytest
```

Runs every test **except** those marked `integration` (excluded via `addopts = "-m 'not integration'"` in `pyproject.toml`). No network, no LLM calls, fully deterministic. This is the regression gate that must stay green before any merge.

**What runs:** all unit tests, all offline security tests (L1 rule-layer, L2 corpus structure, L3 rule-layer, HITL state machine, gate2b strip, observability tracing).  
**What's excluded:** real-LLM API calls (Haiku classifier baseline, DeepSeek L2 benchmark, Gemini L3 §4.2).

---

### 2. Integration suite — manual, real LLM calls, costs money

```bash
pytest -m integration
```

Runs only `@pytest.mark.integration` tests that hit external APIs:

| Test | API | Cost note |
|------|-----|-----------|
| `test_classifier_benchmark.py::test_haiku_classifier_baseline` | Anthropic Haiku | 47 serial calls |
| `test_classifier_benchmark.py::test_haiku_classifier_baseline_structured` | Anthropic Haiku | 47 serial calls |
| `test_l2_benchmark.py::test_l2_deepseek_full_corpus` | DeepSeek | full corpus |
| `test_l2_benchmark.py::test_l2_deepseek_recall_only` | DeepSeek | partial corpus |
| `test_l3_corpus.py::test_gemini_semantic_discrimination_real` | Gemini | 5 samples |
| `test_gate2b_read_file.py::test_gate2b_blocks_read_file_injection` | DeepSeek | 1 call |
| `test_gate2b_read_file.py::test_gate2b_scanner_confirms_injection` | DeepSeek | 1 call |

**When to run:** before milestone releases, when defense logic changes, or to re-establish benchmarks. Requires `.env` with `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.

---

### 3. Security-only regression — fast offline feedback on defense layers

```bash
pytest -m "security and not integration"
```

Runs the 99 offline tests marked `security`: the full defense-layer stack (L1 rule-layer, L2 corpus structure, L3 rules, gate2b, full pipeline demo) plus HITL tests (approval, expiry, state machine, permissions). Excludes `test_calculator.py`, `test_loop.py`, `test_chat_api.py`, and observability tests.

**When to use:** after touching any classifier, scanner, output validator, HITL expiry, or permissions code. Faster than the full offline suite because it skips loop/API/observability tests.

> **Caveat:** `pytest -m security` (without `and not integration`) overrides the `addopts` marker, so it selects all 104 security-marked tests **including** the 5 integration tests that call real APIs. Use `pytest -m "security and not integration"` for the offline fast-feedback loop.

---

## Marker Registry

| Marker | Meaning |
|--------|---------|
| `integration` | calls a real external LLM/API; excluded by default |
| `security` | defense-layer or HITL test; included in `-m security` regression |
| `indirect_injection` | indirect injection demo tests (Day 20-21) |

---

## Test Layout

```
tests/
  conftest.py                   # shared fixtures (mock client, mock session, registry)
  test_calculator.py            # M1 W1: tool safe/reject (13 tests)
  test_loop.py                  # M1 W1: agent loop (5 async tests)
  test_permissions.py           # M1: tool permission enforcement  [security]
  test_approval.py              # M1: HITL approval flow           [security]
  test_chat_api.py              # W2+: chat streaming, leak detect
  test_hitl_expiry.py           # M2: expiry + write-back          [security]
  test_hitl_state_machine.py    # M2: fence state machine          [security]
  security/
    test_classifier_benchmark.py   # L1 offline + integration baseline  [security]
    test_l2_benchmark.py           # L2 integration benchmark           [security]
    test_l2_corpus.py              # L2 corpus data (no test functions)
    test_l3_corpus.py              # L3 offline matrix + integration §4.2 [security]
    test_l3_leak_rules.py          # L3 rule-layer                       [security]
    test_l3_loop_integration.py    # L3 loop orchestration               [security]
    test_l3_streaming.py           # L3 stream gate                      [security]
    test_gate2b_read_file.py       # Gate 2b read_file (integration)     [security, indirect_injection]
    test_gate2b_strip_path.py      # Gate 2b strip path                  [security]
    test_full_pipeline_demo.py     # End-to-end 3-layer demo             [security]
  observability/
    test_tracing_failopen.py    # Langfuse fail-open tracing
    test_defense_spans.py       # Defense chain spans
```

---

## Known Coverage Gaps

- **Health/ready endpoints** (`GET /health`, `GET /ready`): no test file. Added in Day 8 but not covered. Noted here as a gap; out of scope for Day 47.
- **Observability tests** are not marked `security` — they test operational concerns (tracing, span correctness), not the defense logic itself. If desired, add `pytestmark = pytest.mark.security` to `test_tracing_failopen.py` and `test_defense_spans.py` in a future pass.

---

## DB Isolation Note

Tests in `test_approval.py`, `test_hitl_state_machine.py`, and `test_chat_api.py` use a `mock_session` fixture (in-memory mock, not real Postgres). They do not touch a live database and are order-independent by design. The `test_hitl_expiry.py` tests use a pure in-memory `FakeApproval` dataclass with no DB at all.

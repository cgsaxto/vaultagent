# VaultAgent

**English** | [简体中文](README.zh-CN.md)

[![CI](https://github.com/cgsaxto/vaultagent/actions/workflows/ci.yml/badge.svg)](https://github.com/cgsaxto/vaultagent/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

A security-first AI Agent platform. Self-written agent loop (no LangChain / LlamaIndex / LangGraph), defense-in-depth security layers, capability-based tool permissions, human-in-the-loop approval for sensitive actions, and full audit traceability — all running in Docker.

Built as a four-month MVP with a hard $30/month API budget cap. The three-gate architecture, production wiring, cost instrumentation, portable hosted deployment, and measurement-integrity baseline are complete. L1 deliberately remains shadow-only until its pre-committed readiness gates are met — see [Known production gaps](#known-production-gaps).

**Zero-key offline demo (5 min):** Run `./scripts/run_offline_demo.sh` ([docs/DEMO.md](docs/DEMO.md)) to verify the full L1/L2/L3 security gate pipeline, HITL fencing invariants, and frontend security-terminal handling with zero API keys or database required.

**Release status:** `v0.1.0` is the initial public, source-only release. It does
not publish a hosted demo, package-registry artifact, prebuilt image, or the
maintainer-controlled hosted deployment. L1 remains shadow-only and must not be
presented as protecting live traffic.

---

## What is this

Most agent frameworks treat security as an afterthought. VaultAgent inverts that: every tool call passes through a capability check, sensitive actions require human approval, and every step — user message, classifier verdict, tool execution, approval decision — is persisted and queryable. The agent loop is hand-written so the security-relevant control flow (stop-reason handling, tool dispatch, iteration caps) is fully owned and auditable, not hidden inside a framework.

The threat model is taken seriously: an indirect prompt injection demo (see `tests/security/`) proves that the input gate alone is not enough — retrieved content is a second entry point the first gate never sees. That finding drives the Month 2 roadmap.

---

## Architecture

The diagram below traces the current production pipeline. L2 and L3 enforce their decisions. L1 runs on both `/chat` and `/chat/stream`, but remains **shadow-only**: it records what it would have decided and never blocks the request while the Day 84 readiness cohort is still accumulating.

```mermaid
flowchart TD
    User([User]) --> UI[Next.js Chat UI]
    UI -->|POST /chat or /chat/stream| Gate1{{"L1: Input Classifier\nDeepSeek · shadow-only"}}

    Gate1 -->|benign or malicious\nobserve, do not enforce| Loop[Agent Loop\nself-written dispatcher]

    Loop --> StopReason{stop_reason?}
    StopReason -->|end_turn| Gate3
    StopReason -->|tool_use| Perm{{"Capability Check\n(scope-based)"}}

    Perm -->|denied| Denied[tool_call_denied]
    Perm -->|allowed| Approval{{"Requires approval?"}}

    Approval -->|yes| Pending["pending_approval\n+ approval_id"]
    Pending -.->|"POST /approvals/:id/approve"| Execute
    Approval -->|no| Execute[Execute Tool]

    Execute --> Tools["calculator / retrieve / send_email / read_file"]
    Tools -->|tool result| Gate2{{"L2: Tool-Output Auditor\n(DeepSeek, Precision=1.0 Recall=1.0)"}}
    Gate2 -->|injection detected| Tainted["tainted — strip/reject\naudit_log: indirect_injection_detected"]
    Gate2 -->|clean| Loop
    Tools -->|retrieve| RAG[(pgvector\nGemini embeddings)]

    Gate3{{"L3: Output Validator\nrule layer → BLOCK/FLAG/PASS\nGemini second opinion on FLAG+PASS"}}
    Gate3 -->|BLOCK / LEAK_DETECTED| Suppressed["reply suppressed\naudit_log: data_leak_blocked"]
    Gate3 -->|clean| Reply([Reply to user])

    Loop -.observers.-> Audit[(Postgres:\nconversations / messages /\ntool_calls / audit_log)]
    Gate1 -.-> Audit
    Gate2 -.-> Audit
    Gate3 -.-> Audit
    Approval -.-> Audit

    style Gate1 fill:#D5E8F0,stroke:#2E75B6
    style Gate2 fill:#D5E8F0,stroke:#2E75B6
    style Gate3 fill:#D5E8F0,stroke:#2E75B6
    style Perm fill:#D5E8F0,stroke:#2E75B6
    style Approval fill:#D5E8F0,stroke:#2E75B6
    style Audit fill:#E8E8E8,stroke:#888
    style Tainted fill:#FFE6E6,stroke:#C00
    style Suppressed fill:#FFE6E6,stroke:#C00
```

**Defense-in-depth rationale:** L1 sees user input only — it never sees retrieved content. L2 closes that gap by auditing tool results before they enter the agent's context. L3 is the last line: a cross-vendor (Gemini) second opinion on the agent's final reply, independent of the Claude model that generated it. An attacker who compromises Claude cannot compromise its own verifier.

### Model roles

VaultAgent uses three providers in fixed roles (no new providers will be added). The cross-vendor design is intentional: a Claude model that has been hijacked cannot compromise its own Gemini verifier.

| Provider | Model | Role |
|---|---|---|
| Anthropic | Claude Sonnet 4.6 | Primary agent reasoning |
| Google | Gemini 2.5 Flash | RAG embeddings + L3 cross-vendor second opinion |
| DeepSeek | deepseek-v4-flash | L1 input classifier + L2 tool-output auditor |

### Three-gate responsibility map

| Gate | Inspects | Injection direction | Model | Production behavior |
|---|---|---|---|---|
| **L1** | user input | direct (inbound) | DeepSeek v4-flash | shadow observation on run + stream; not enforced |
| **L2** | tool output | indirect (inbound) | DeepSeek v4-flash | enforced at Gate 2a (chunk) + Gate 2b (loop) |
| **L3** | agent final reply | data exfiltration (outbound) | rule layer + Gemini 2.5 Flash | enforced at run + stream loop boundaries |

### Multi-model verification loop: why three vendors

```mermaid
flowchart LR
    C["Claude Sonnet 4.6<br/>Primary agent<br/>(may be injection-hijacked)"]
    D["DeepSeek<br/>Defense layer L1+L2<br/>(independent injection judgment)"]
    G["Gemini 2.5 Flash<br/>Verification layer L3<br/>(independent leak judgment)"]

    C -.->|"If hijacked,<br/>self-verification unreliable"| C
    D -->|different vendor,<br/>no shared pollution context| CHECK1["Independent injection verdict"]
    G -->|only receives query+reply,<br/>not the full polluted context| CHECK2["Independent leak verdict"]

    style C fill:#16213e,stroke:#e94560
    style D fill:#1a2e1a,stroke:#16c79a
    style G fill:#1a2e1a,stroke:#16c79a
```

**Core argument:** If the primary agent (Claude) is injection-hijacked, letting it self-verify using the same polluted context is a common-mode failure — the pollution source simultaneously affects both generation and self-inspection. The three-model architecture means:

- **L1/L2 (DeepSeek)** independently judges whether input/tool output contains injection, from a different vendor
- **L3 (Gemini)** only receives the "original query + final reply" pair (**not the full polluted context**), and independently judges exfiltration from outside

This is the concrete implementation of "the defense must not trust what it is defending." Three vendors = three independent failure domains.

**Live evidence boundary.** L1 now supplies production shadow observations but is not an enforcement claim. L2 has live evidence from the Month 2 indirect-injection demo (`inj-031`, see `docs/DAY50_RETRO.md`). L3's Gemini verifier was wired into `/chat` in Day 60 and has production clean/block evidence plus a Day 71 assembled-form benchmark. On the streaming path, a late verdict now terminates the client stream and retracts the displayed turn; this is client-side containment, not a claim that bytes already observed by a modified client or transport recorder can be cryptographically recalled.

### Audit trail: tamper-evident hash chain & reconstructable defense decisions

Defense decisions are persisted to `audit_log` where applicable and mirrored through structured `structlog` events. Each newly written `audit_log` entry is linked via canonical SHA-256 hash chaining (`chain_seq`, `prev_hash`, `entry_hash` in `src/vaultagent/security/audit_chain.py`, serialized on PostgreSQL with `pg_advisory_xact_lock`, with optional out-of-band HMAC-SHA256) and can be verified offline (`python -m vaultagent.security.audit_chain --file <export.jsonl>`) to detect post-hoc row modification, deletion, or reordering. The `detection_stage` and server-generated `conversation_id` fields reconstruct the request chain without relying on caller-declared labels. Langfuse adds trace/span visualization when enabled; trace-independent L1/L2/L3 usage logs preserve cost attribution when Langfuse is disabled. Tracing always fails open so an observability outage cannot take down chat.

---

## HITL Approval State Machine

One logical approval flows through six states. The diagram is the source of truth for how `approve`, `reject`, expire, and failure land — and why duplicate side effects are structurally impossible.

```mermaid
stateDiagram-v2
    [*] --> pending: tool needs approval

    pending --> in_progress: approve passes guard<br/>(fence + commit, before execute)
    pending --> rejected: reject
    pending --> expired: lazy expire (300s)

    in_progress --> approved: execute + resume + persist ok
    in_progress --> failed: resume/persist raises<br/>(system:resume_failed)
    in_progress --> failed: lazy timeout 60s from fence<br/>(system:inflight_timeout)

    approved --> [*]
    rejected --> [*]
    expired --> [*]
    failed --> [*]

    note right of in_progress : fenced before execute: any later failure cannot be retried → no duplicate side effect
    note right of pending : guard: only pending accepts approve/reject. reject on in_progress → 409. all terminal states reject retry.
```

**`in_progress` is a fence, not a status.** It is not a passive "currently executing" marker — it is actively pushed and committed to the database *before* `execute()` is called. Its position in the diagram (between `pending` and the two result states) makes the invariant visual: any tool execution must pass through this gate. Once fenced, the `pending` state is gone and the retry path is physically closed.

**Two paths to `failed`, distinguished by `reviewed_by`.** `system:resume_failed` means the tool ran but the resume call crashed immediately. `system:inflight_timeout` means lazy convergence fired — the process died after fencing, and the 60-second inflight TTL (measured from `fenced_at`, not `created_at`) expired before cleanup. Both land in `failed`, but the audit record distinguishes them so a post-mortem can tell whether the tool executed or not.

**Guard invariant — the safety proof.** Only `pending` accepts `approve` or `reject`. An `in_progress` approval that receives a reject returns 409 (it cannot pretend nothing happened). All four terminal states (`approved` / `rejected` / `expired` / `failed`) reject every retry. Combined with the fence, this is the complete argument that duplicate side effects cannot occur: the retry channel closes before `execute()` is ever called.

---

## Design decisions

### Fence before execute: why try/except is not enough

The naive fix for "what if approve or resume fails" is to wrap both in try/except. That solves the wrong problem.

Tool side effects (sending an email, writing a file) are not inside a database transaction and cannot be rolled back. If `execute()` succeeds but `resume()` raises, the approval row stays `pending`. The next retry call sees `pending`, passes the guard, and the tool runs again — duplicate email sent.

The fix is to move the state transition *before* `execute()`, not after. The approve endpoint:
1. Checks that status is `pending` (guard)
2. Updates status to `in_progress` and commits — **this is the fence**
3. Then calls `execute()` and `resume()`

Once the fence commits, the `pending` state is gone. Any subsequent call to approve sees `in_progress` and returns 409. The retry channel closes before the tool ever runs. Any failure after the fence lands in `failed`, which also returns 409 on retry. Duplicate side effects are structurally impossible.

This is why the state machine has six states: the fence state (`in_progress`) exists specifically to close the retry window before tool execution begins. The two failure zones are distinct — a failure *before* execute is clean (nothing happened, safe to surface as a rejection); a failure *after* execute is dirty (the tool may have run, must not retry, must return an unambiguous error to the caller).

### Option A: non-streaming HITL

HITL means the server holds a pending decision while a human reviews. Holding an open HTTP streaming connection during that wait collides with reverse proxy timeouts (typically 60 seconds) — the connection drops and there is no longer anything to resume into.

Option A avoids the problem entirely: `POST /chat` returns immediately with `pending_approval` and an `approval_id` when a tool requires approval. The frontend displays the approval card; the human acts. `POST /approvals/:id/approve` is a separate, short-lived request fully decoupled from the original connection. No streaming connection is held open during human decision time.

Option B (SSE long-poll with streaming resume) is reserved for Month 4 once the core HITL flow is stable. The non-streaming path trades streaming UX for reliability at MVP stage — a clean tradeoff given that approval latency is human-gated anyway.

### Lazy expire: two convergences, different semantics

Approvals expire without a background worker. Expiry is evaluated on read and written back opportunistically — no cron job, no additional process to operate.

There are two distinct lazy convergences with different semantics and TTLs:

| Transition | What it means | TTL | Measured from |
|---|---|---|---|
| `pending → expired` | Tool was **never executed** | 300 s | `created_at` |
| `in_progress → failed` | Tool **may have executed** (process died after fence) | 60 s | `fenced_at` |

The distinction matters for incident response. An `expired` approval is clean — nothing happened, safe to retry the original request from scratch. A `failed` approval is ambiguous — the tool may have run, so a retry risks a duplicate; a human needs to verify before re-approving. The audit field `reviewed_by` (`system:inflight_timeout` vs `system:resume_failed`) lets a post-mortem determine which case applies.

The inflight TTL is measured from `fenced_at`, not `created_at`. An approval that sat in `pending` for 270 seconds before being approved should not immediately enter a 60-second inflight window that is already 270 seconds stale.

---

## Tech stack

Python, FastAPI (async throughout), Pydantic v2, SQLAlchemy 2.0, Postgres + pgvector, structlog, Docker Compose, and a Node 24 / Next.js 16 / React 19 chat UI. Local development uses Docker Compose; the maintainer reference deployment uses Vercel for the frontend, Render for the Docker backend, and Neon PostgreSQL 17 + pgvector for data. The source remains self-hostable and does not require those providers.

---

## Getting started

### Prerequisites

Docker and Docker Compose. API keys for Anthropic, Google Gemini, and DeepSeek.

### Setup

```bash
# 1. Copy the environment template
cp .env.example .env

# 2. Edit .env — these are required:
#    ANTHROPIC_API_KEY=replace-me
#    GEMINI_API_KEY=replace-me
#    DEEPSEEK_API_KEY=replace-me
#    DEEPSEEK_BASE_URL=https://api.deepseek.com
#    POSTGRES_PASSWORD=your_secure_password   # required — compose will refuse to start without it

# 3. Build and start the three services (backend / db / frontend)
docker compose up --build -d

# 4. Verify process and database readiness
#    The backend entrypoint applies Alembic migrations before Uvicorn starts.
curl --fail http://localhost:8000/health
curl --fail http://localhost:8000/ready

# 5. Optional — ingest the synthetic sample (calls Gemini embeddings)
docker compose exec backend python -m vaultagent.cli /app/docs/sample.md

# 6. Open the app
#    http://localhost:3000
```

For host-run commands such as Alembic or the Day 80 report, start only Postgres with
`docker compose up -d db`. Wait for `docker compose ps db` to report `healthy` before
running the command; the host `DATABASE_URL` uses `localhost:5432`, while the backend
container uses the Compose service hostname `db`.

> **Note on ingest paths:** the path you pass to `ingest` must be reachable *inside the container*, not a host path. A sample document lives at `docs/sample.md` (mounted into the backend) so step 5 works out of the box.

### Required environment variables

`.env.example` is the safe local template. The full server/build variable
contract and hosted topology are in the
[deployment guide](docs/DEPLOYMENT.md). The essentials:

| Variable | Required | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY` | yes | Sonnet primary agent |
| `ANTHROPIC_BASE_URL` | no | Override only if using a proxy |
| `ANTHROPIC_MODEL` | no | Defaults to the configured Sonnet model |
| `GEMINI_API_KEY` | yes | RAG embeddings + L3 verifier |
| `POSTGRES_PASSWORD` | yes | Compose refuses to start if unset |
| `DEEPSEEK_API_KEY` | yes | Live L1 input classification and L2 tool-output scanning |
| `DEEPSEEK_BASE_URL` | yes | DeepSeek OpenAI-compatible API base URL |
| `DB_ECHO` | no | Defaults to `false`; enable only for explicit local SQL debugging |
| `CORS_ALLOWED_ORIGINS` | production | Exact comma-separated frontend origin(s) |
| `NEXT_PUBLIC_API_BASE` | production | Public backend origin embedded at frontend build time; never a secret |

---

## What it can do today

- [x] **Self-written agent loop** — single-responsibility dispatcher, Protocol-typed for test injection, custom exceptions, parallel tool use, three-branch `stop_reason` handling, iteration cap
- [x] **RAG end-to-end** — Gemini embeddings + pgvector, `ingest` CLI → `retrieve` tool
- [x] **L1: input classifier** — DeepSeek deepseek-v4-flash, Precision=0.962 Recall=1.0 F1=0.980 (47-sample corpus, structured baseline 2026-06-11). Runs in shadow mode on `/chat` and `/chat/stream`; server-linked observations feed the Day 84 readiness gate, but no verdict is enforced yet
- [x] **L2: tool-output auditor** — DeepSeek deepseek-v4-flash, Precision=1.0 Recall=1.0 on a 15-sample corpus, scans tool results for indirect injection before they enter the agent's context. **Wired into production `/chat`** — caught a live indirect-injection attempt in the Month 2 demo (`docs/DAY50_RETRO.md`)
- [x] **L3: output validator** — deterministic rule layer + Gemini second opinion, wired into production run and stream paths; production clean/block evidence and trace-independent token usage are recorded in `docs/SECURITY_BENCHMARK_M2.md`
- [x] **Three-layer defense chain demo** — `tests/security/test_full_pipeline_demo.py` runs an end-to-end attack (RAG-embedded injection → agent output exfiltration attempt) and verifies each gate fires at the correct position
- [x] **Capability-based permissions** — scope checks gate every tool call before execution
- [x] **Human-in-the-loop approval** — six-state state machine (`pending → in_progress → approved/failed`, plus `rejected`/`expired`) with a fenced commit before `execute()` so duplicate side effects are structurally impossible; Next.js approval card lets a human approve/reject sensitive tool calls from the UI
- [x] **Langfuse observability** — when enabled, conversations and LLM/tool/security calls are linked as traces and spans; independent structured usage events preserve attribution when it is disabled, and all tracing remains fail-open
- [x] **Full tamper-evident audit trail** — every user message, classifier verdict, tool call, and approval decision persisted to Postgres with SHA-256 hash-chained `audit_log` entries (`chain_seq` / `prev_hash` / `entry_hash`) and an offline forensic verifier (`src/vaultagent/security/audit_chain.py`)
- [x] **Deterministic PII minimization & zero-width hardening** — checksum-verified structured PII detection/redaction (`src/vaultagent/security/privacy.py`: Luhn+IIN cards, MOD-97 IBANs, mod-23 Spanish DNI/NIE, US SSN, non-doc emails, E.164 phones) and Unicode `Cf` invisible-character stripping in `leak_rules.py`, verified offline on a 76-case corpus (`tests/security/test_privacy_and_evasion_corpus.py`, separate from live LLM benchmarks)
- [x] **Structured logging** — structlog throughout; SQL parameter echo is disabled by default to keep user/audit content out of production logs
- [x] **Security benchmark** — `docs/SECURITY_BENCHMARK_M2.md`: per-layer confusion matrices, routing pipeline diagram, known-limitation inventory, open Day 48 vectors
- [x] **Dockerized** — `docker compose up` brings up backend, db, frontend
- [x] **Minimal Next.js chat UI** — security verdicts surface as typed terminal states: pre-release output block, post-review retraction, verifier-unavailable containment, and awaiting approval; the HITL approval card remains available for sensitive actions

---

## Known production gaps

These are the current production boundaries after the deployed Day 98–100 security-terminal closure; closed Month 2/3 gaps are not kept here as if they were still open:

| Gap | Detail | Priority |
|---|---|---|
| L1 not enforced | L1 runs in shadow mode on both chat paths. Enforce review requires the Day 84 policy-v1 gates: at least 500 valid verdicts across 30 days, resolved failures, ≥95% valid-verdict token coverage, and completed human quality checks. | High |
| Streaming transport disclosure boundary | A late verdict now cancels the reader, retracts the visible turn, clears queued text, and fails closed for persistence/completion. A modified client or transport recorder may still retain bytes it observed before that verdict; the UI containment must not be described as cryptographic recall. | High |
| L2 sample size | P=R=1.0 holds on a 15-sample corpus — encouraging, but too small to claim statistical confidence. | Medium |
| Segmented-leak boundary | The rule layer misses assembled fragments; Gemini detected the full-secret-present E1–E3 forms 3/3, but E4 has undefined ground truth and remains unverified. | Medium |

---

## Roadmap (Months 3–4)

**Month 2 (done) — three gates, HITL, observability.** L2 (DeepSeek tool-output auditor) and L3 (rule layer + Gemini second opinion) were built, benchmarked, and the Month 1 indirect-injection demo flipped from "got through" to "caught." HITL grew a fenced six-state machine plus a Next.js approval card, and Langfuse tracing now covers the agent loop and all three gates. What's left is closing the gap between "benchmarked" and "protecting live traffic" — see [Known production gaps](#known-production-gaps).

**Month 3 (done) — production wiring + cost accounting.** L1 moved from disabled to production shadow observation, L3 Gemini was wired into the live path, per-layer usage attribution was closed, and the segmented-leak corpus received real Gemini observations. The independent red-team harness remains a separate research project rather than being merged into VaultAgent.

**Month 4 (done) — deployed hardening and `v0.1.0` source release.** Railway originally hosted the frontend, backend, and a self-managed `pgvector/pgvector:pg16` service for the Day 119–120 release validation. Work through Day 118 established the clean public-source history, reproducible gates, and fail-safe release transaction. Day 119–120 closed the remaining backend security paths: request-isolated content-free L2/L3 audit persistence, sanitized tool-call storage, L2/L3 coverage after HITL approval, production retrieval wiring with real tool-use correlation, content-free traces/logs, and provider-client shutdown. After release, the maintainer deployment was migrated to Vercel, Render, and Neon with an encrypted PostgreSQL 17 restore rehearsal and exact data-parity check, removing Railway as a runtime dependency. The canonical source repository is public; the frozen audit archive and interactive maintainer deployment remain unlisted, and the release contains no binary assets. See [source provenance](docs/PROVENANCE.md), [release procedure](docs/RELEASE.md), [Day 119–120 evidence](docs/evidence/day119-120/README.md), and [`v0.1.0` release evidence](docs/evidence/v0.1.0/README.md). L1 continues to accumulate natural shadow observations only.

---

## Project structure

```
src/vaultagent/
  agent/              # self-written agent loop + dispatcher (loop.py wires L2/L3 hooks)
  api/
    app.py            # create_app() factory; owns shared provider clients
    dependencies.py   # per-request Agent, registry, L2 auditor, and audit buffer
    routers/          # health, chat (+ stream, approvals)
  hitl/               # lazy expire mechanism for pending approvals
  observability/      # Langfuse tracing wrapper, fail-open _NullTrace
  rag/                # ingest, chunk, embed (Gemini), search over pgvector
  security/
    audit.py             # content-free scalar-only security audit buffer
    audit_chain.py       # SHA-256 / HMAC-SHA256 tamper-evident audit chain + CLI verifier
    classifier.py        # L1 — input classifier (DeepSeek)
    tool_auditor.py      # L2 — tool-output auditor (DeepSeek)
    output_validator.py  # L3 — Gemini second opinion
    leak_rules.py        # L3 — deterministic rule layer (with Unicode Cf normalization)
    l3_streaming.py      # L3 — StreamLeakGate for the streaming path
    privacy.py           # deterministic checksum-verified PII detection & redaction
    permissions.py       # capability/scope definitions
  tools/              # calculator (AST), retrieve, send_email, read_file, time
frontend/             # Next.js chat UI + HITL approval card
tests/
  security/           # injection_samples.json, L1/L2/L3 corpora + benchmarks, full-pipeline demo
docs/
  sample.md                 # demo document for RAG
  THREAT_MODEL.md           # assets, trust boundaries, risks, release posture
  DEPLOYMENT.md             # safe Compose + hosted reference deployment
  DEMO.md                   # zero-key offline demo + maintainer release checks
  RELEASE.md                # public-source release transaction and rollback
  SECURITY_BENCHMARK_M2.md  # Month 2 quantified benchmark report
  DAY50_RETRO.md            # Month 2 end-to-end demo findings
  MONTH1_DAILY_PLAN.md
PROJECT_PLAN.md        # full plan + weekly/monthly reflections (§14) + decision log (§13)
demo_day50.py           # isolated demonstration of L1/L2/clean-path/HITL/L3 mechanisms
LICENSE                 # Apache License 2.0
SECURITY.md             # private vulnerability reporting policy
CONTRIBUTING.md         # development, testing, and contribution contract
CHANGELOG.md            # unreleased and versioned changes
```

---

## Project governance

- [Security policy and private vulnerability reporting](SECURITY.md)
- [Threat model, trust boundaries, and accepted risks](docs/THREAT_MODEL.md)
- [Safe local and hosted deployment guide](docs/DEPLOYMENT.md)
- [Reproducible zero-key demo](docs/DEMO.md)
- [Release procedure and rollback](docs/RELEASE.md)
- [Contribution guide and required checks](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)
- [Apache License 2.0](LICENSE)

There is no bug-bounty program, CLA, or DCO requirement for the initial public
release. Security reports must not be filed as public issues.

---

## License

VaultAgent is licensed under the [Apache License 2.0](LICENSE).

---

## Notes

This is a learning-first build: the agent loop, security layers, and permission system are written by hand to keep the security-relevant control flow fully owned and auditable. The commit history is part of the record.

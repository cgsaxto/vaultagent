# VaultAgent threat model

Status: pre-release baseline

Last reviewed: 2026-07-28

Applies to: current `main` before `v0.1.0`

## Purpose and security claim

VaultAgent is a single-tenant research MVP for demonstrating explicit,
defense-in-depth control flow around an LLM agent. It is not an authentication
system, a multi-tenant service, a secret store, or a security boundary for
high-risk production data.

The defensible claim is narrow:

- capability checks and human approval constrain registered tool execution;
- L2 enforces tool-output inspection before content re-enters the agent loop;
- L3 enforces output validation before completion and fails closed when its
  verifier is unavailable;
- security decisions and tool activity are attributable in audit data; and
- L1 records production-shaped shadow observations but does not block traffic.

No model-based control is assumed to be perfect. A control that has only a
small benchmark corpus is described as measured evidence, not proof.

This model uses the
[OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/llm-top-10/)
as a taxonomy. The risk decisions below are based on VaultAgent's actual code
and deployment, not on OWASP category coverage alone.

## In-scope system

```mermaid
flowchart LR
    Visitor["Browser / operator"]
    Frontend["Next.js frontend"]
    Backend["FastAPI backend"]
    DB[("Postgres + pgvector")]
    Claude["Anthropic Claude"]
    DeepSeek["DeepSeek"]
    Gemini["Google Gemini"]
    Langfuse["Langfuse (optional)"]
    Tools["Local/demo tools"]
    CICD["GitHub CI → Railway"]

    Visitor -->|"prompt, approval decision"| Frontend
    Frontend -->|"HTTP / SSE"| Backend
    Backend -->|"messages + tool context"| Claude
    Backend -->|"user input / tool output"| DeepSeek
    Backend -->|"documents, queries, final reply"| Gemini
    Backend -->|"messages, audit and approval state"| DB
    Backend -->|"content-free trace metadata when enabled"| Langfuse
    Backend -->|"capability + HITL fence"| Tools
    CICD -->|"tested container images"| Frontend
    CICD -->|"tested container images"| Backend
```

In scope:

- the browser-visible Next.js client;
- `/chat`, `/chat/stream`, approval, liveness, and readiness routes;
- the self-written agent loop and registered tools;
- L1, L2, L3, capability, HITL, persistence, logging, and tracing paths;
- operator-driven RAG ingestion and retrieval;
- Docker, GitHub Actions, and the current Railway reference deployment.

Out of scope:

- provider-side training, retention, account security, and model internals;
- browser extensions, modified clients, TLS termination, and traffic recorders;
- operator workstation security and credentials stored outside this repository;
- availability guarantees, disaster recovery, backups, or regulatory
  compliance;
- public anonymous service, multi-tenancy, and real email delivery.

## Assets and security objectives

| Asset | Objective |
|---|---|
| Model and infrastructure credentials | Never enter source, frontend bundles, prompts, traces, screenshots, or logs. |
| User prompts, replies, documents, and tool data | Limit disclosure to the components required for the selected operation. |
| Conversation, approval, and audit rows | Preserve integrity and attribution; do not imply tenant isolation that does not exist. |
| Tool side effects | Require capability authorization and, where configured, a committed approval fence before execution. |
| Security verdicts and cohort data | Preserve stage, conversation attribution, failure meaning, and exclusion integrity. |
| Provider budget and service availability | Prevent untrusted anonymous use from consuming unrestricted paid model calls. |
| Source, dependencies, and images | Build from pinned, scanned inputs and run application containers as non-root users. |

## Actors and entry points

Potential threat actors:

- an untrusted user crafting direct prompt injection or expensive requests;
- a malicious document author placing indirect instructions in RAG content;
- a compromised or incorrect model/provider response;
- a user attempting to replay or race an approval;
- a modified frontend or transport recorder retaining streamed bytes;
- a contributor or dependency introducing a secret or supply-chain weakness;
- an operator misconfiguring CORS, tracing, credentials, or database exposure.

Primary entry points:

- JSON request bodies to `/chat` and `/chat/stream`;
- approval identifiers sent to the approve/reject routes;
- documents ingested by an operator through the CLI;
- tool arguments selected by the model;
- environment variables and image build arguments;
- dependency and container updates;
- browser handling of SSE events.

The project exposes no public document-upload endpoint. Ingestion authority
therefore belongs to the operator, but an operator may still ingest an
untrusted document.

## Trust boundaries and data disclosure

### Browser to application

The frontend is a presentation client, not a trusted enforcement point.
Security-terminal events cancel the reader, clear queued text, retract the
visible answer, and unlock the composer. A modified client or network recorder
may retain bytes received before a late verdict. Retraction is containment, not
cryptographic recall.

`NEXT_PUBLIC_*` values are embedded in the browser bundle and are public by
definition. Model, database, Railway, and Langfuse credentials must never use
that prefix.

### Application to model providers

| Provider | Data sent by current code |
|---|---|
| Anthropic | System prompt, user messages, conversation context, tool requests, and tool results needed by the primary agent. |
| DeepSeek | L1 user input and L2 document chunks or tool outputs being classified for injection. |
| Google Gemini | Documents and queries used for embeddings; original query plus final response used by L3 verification. |

Provider processing is an external trust boundary. Do not submit personal,
regulated, customer, production, or secret material unless the operator has
separately reviewed the applicable provider terms and configured the account
accordingly. VaultAgent makes no provider-retention guarantee.

### Application to Postgres and Langfuse

Postgres stores conversations, messages, tool inputs, sanitized tool outputs,
approvals, and audit data. L1/L2/L3 security rows are content-free: they retain
lengths, verdicts, categories, stages, confidence, correlation identifiers,
failure types, and usage metadata, but not user text, scanner/verifier reasons,
tainted snippets, or provider exception bodies. The current schema uses the
fixed identity `local-dev`; it provides no tenant isolation or user
authorization.

When Langfuse is enabled, the application sends content-free trace metadata:
message counts, input-field names, response/query lengths, status, verdicts,
and token usage. Prompt, response, tool input/output, and verifier-prompt text
are not attached to traces. Tracing still crosses an external trust boundary
and fails open for availability, so operators must review Langfuse retention
and access controls before enabling it.

### Application to tools

Capability scopes gate every registered tool before execution. `read_file`
also resolves paths, rejects symlink/path traversal, restricts reads to its
configured local root, limits size, and rejects binary/non-UTF-8 content.
The root comes from `READ_FILE_ALLOWED_ROOT` (default `data`) and is mounted
read-only at `/app/data` by the Compose reference configuration. Operators
remain responsible for ensuring that directory contains only intentionally
disclosed files.

`send_email` requires human approval but its handler is a stub: it returns a
demo string and does not send email. The approval state machine demonstrates
side-effect fencing; it must not be represented as an integrated mail system.

## Security controls and limitations

### L1 — input classifier

- DeepSeek classifies both chat paths and records server-linked observations.
- L1 remains shadow-only: malicious and classifier-error verdicts do not block
  the request.
- Enabling enforcement requires the unchanged Day 84 policy-v1 gates; source
  changes, demo requests, and synthetic traffic cannot substitute for the
  natural cohort.

### L2 — tool-output auditor

- Gate 2a removes poisoned RAG chunks before they enter model context.
- Gate 2b audits other tool outputs at the loop boundary.
- Request-local auditors prevent cross-request audit state, and Gate 2a uses
  the real tool-use ID supplied by the dispatcher.
- Sanitized output is the only form sent to the next model call, observers, or
  `tool_calls`; approved HITL output follows the same L2 path.
- Scanner errors fail closed for the affected tool content.
- The reported precision/recall result comes from a 15-sample corpus and is
  not statistical assurance for arbitrary content.

### L3 — output validator

- Deterministic rules block high-confidence credential-like output.
- Gemini independently evaluates rule FLAG/PASS output using the original
  query and final response, not the complete potentially polluted context.
- Verifier failure is a distinct fail-closed state and must not be described as
  confirmed leakage.
- Initial, streaming, and HITL-resumed replies all record content-free L3 audit
  decisions; terminal streams persist the decision without the transcript.
- Segmented secrets assembled across fragments remain a documented boundary;
  existing Gemini observations are limited in size.

### Capability and human approval

- The default session has `READ_LOCAL` and `EXTERNAL_API`, but not
  `SENSITIVE`, `WRITE_LOCAL`, or `SYSTEM`.
- Only `pending` approvals may transition through the committed
  `in_progress` fence to execution.
- Terminal, expired, failed, or already executing approvals reject retries.
- Approval identifiers are not an authentication mechanism. Anyone able to
  reach the unprotected API and obtain an identifier is within the same
  `local-dev` trust domain.

### Audit-log hash chaining (forensic integrity)

- Persisted `audit_log` rows support tamper-evident SHA-256 hash chaining
  (`chain_seq`, `prev_hash`, `entry_hash` via `src/vaultagent/security/audit_chain.py`
  and Alembic revision `e7a1b2c3d4f5`), committing to canonicalized JSON over
  `(chain_version, chain_seq, prev_hash, id, event_type, actor, payload, created_at)`
  starting from `GENESIS_HASH` (`64` hex zeros).
- On PostgreSQL, `append_chained_audit_logs` acquires a transaction-scoped
  advisory lock (`pg_advisory_xact_lock`) before reading the current chain tip
  so concurrent writers cannot fork sequence numbers.
- Offline forensic verification (`verify_audit_chain` /
  `python -m vaultagent.security.audit_chain --file <export.jsonl>`) detects
  post-hoc field modification, row deletion, sequence gaps, insertion, and
  reordering, and supports optional out-of-band HMAC-SHA256 verification.
- **Explicit boundary:** plain SHA-256 chaining detects single-row or partial
  tampering against a known chain tip, but cannot stop an adversary with full
  database write privileges from rewriting every subsequent row unless an
  external append-only checkpoint or out-of-band HMAC key outside the database
  trust domain is used.

### Privacy and data minimization

- L1/L2/L3 security audit persistence uses the scalar-only allowlist in
  `SecurityAuditBuffer` (`src/vaultagent/security/audit.py`), blocking prompts,
  replies, snippets, and provider error bodies from entering `audit_log`.
- `src/vaultagent/security/privacy.py` provides deterministic, checksum-verified
  detection and redaction for structured PII: ISO/IEC 7812 payment cards (IIN +
  Luhn), ISO 13616 IBANs (country length + MOD-97-10), Spanish DNI/NIE (mod-23
  check letters), SSA-range-checked US SSNs, non-documentation email addresses,
  and E.164 international phone numbers, emitting only content-free scalar
  summaries (`pii_count`, `pii_kinds`, and truncated SHA-256 fingerprints).
- Both `leak_rules.scan_for_leaks` and `privacy.scan_pii` strip Unicode format
  (`Cf`) invisible characters (ZWSP, ZWNJ, ZWJ, soft hyphen, BOM, bidi controls)
  before matching so zero-width insertions cannot split structured tokens.
- **Explicit boundary:** deterministic detectors cover structured identifiers
  only (verified offline on the 76-case corpus in
  `tests/security/test_privacy_and_evasion_corpus.py`); they do not claim
  coverage of unstructured contextual PII or regulatory compliance.

### Build and deployment

- GitHub CI runs locked backend/frontend tests, dependency audits, full-history
  secret scanning, workflow lint, image builds, an offline frontend source
  build, and non-root runtime checks.
- Railway waits for successful GitHub CI before a matching source change
  builds.
- These controls protect release integrity; they do not add runtime
  authentication, rate limits, backups, or provider-budget enforcement.

## Risk register

Likelihood and impact are qualitative for this research MVP.

| ID | Threat and OWASP alignment | Likelihood / impact | Current controls | Residual risk and release decision |
|---|---|---|---|---|
| TM-01 | Direct prompt injection (`LLM01`) | High / Medium | L1 observation, capability checks, L3 | L1 does not block. **Accepted only for operator-controlled use; no L1 enforcement claim.** |
| TM-02 | Indirect injection through RAG/tool data (`LLM01`, `LLM04`, `LLM08`) | Medium / High | L2 Gate 2a/2b, L3, operator-only ingestion | Corpus is small and provider judgment can fail. **Documented limitation; synthetic offline demo only.** |
| TM-03 | Sensitive output or cross-session disclosure (`LLM02`, `LLM05`, `LLM07`) | Medium / High | Rule layer, Gemini L3, fail-closed terminal states | Late streamed bytes cannot be recalled; fixed `local-dev` has no tenant boundary. **Do not use real sensitive or multi-user data.** |
| TM-04 | Tool misuse or approval replay (`LLM06`) | Medium / High | Capability scopes, path sandbox, committed HITL fence, terminal-state guards | API caller identity is not verified. **Tools remain demo/operator-only; no real email integration.** |
| TM-05 | Anonymous model-cost abuse / denial of wallet (`LLM10`) | High / High if URL is public | Iteration limits and provider account budgets only | No API authentication or rate limiting. **Release blocker for publishing an interactive URL; Railway URL remains unpublished.** |
| TM-06 | Dependency, CI, or image compromise (`LLM03`) | Low / High | Lockfiles, digest/action pins, audits, Gitleaks, non-root images, CI-before-deploy | Registry/provider compromise and zero-days remain possible. **Re-scan at release and disclose findings.** |
| TM-07 | Trace, log, or database content exposure (`LLM02`) | Medium / High | `SecretStr`, SQL echo off, content-free security audit/log/trace metadata, sanitized tool output, ignored `.env*` | Conversation messages, tool inputs, approvals, and clean/sanitized tool outputs are intentionally persisted. **Use synthetic data; restrict database and provider access.** |
| TM-08 | Poisoned or unauthorized vector content (`LLM04`, `LLM08`) | Medium / High | Operator-only ingestion, L2 chunk filtering | No document ownership or tenant ACL. **Single trusted operator only.** |
| TM-09 | Hallucination or overreliance (`LLM09`) | High / Medium | Security gates, explicit approval for configured actions | Gates do not establish factual correctness. **No consequential decision or factual-accuracy claim.** |
| TM-10 | Misconfiguration or credential disclosure | Medium / High | `.env*` ignores, secret scans, server-only settings, CI | Operators can still paste secrets into logs, prompts, screenshots, or public build args. **Deployment guide requires placeholder-only evidence and rotation on exposure.** |

## Public-release posture

For `v0.1.0`:

- publish source, documentation, screenshots, and deterministic offline
  reproduction steps;
- do not publish or link an interactive Railway frontend/backend URL;
- do not invite anonymous users to submit prompts to maintainer-funded models;
- keep L1 explicitly shadow-only unless its pre-committed gates later pass;
- do not claim authentication, multi-tenancy, rate limiting, production data
  suitability, cryptographic recall, or provider-independent confidentiality.

An interactive public demo requires a separate reviewed change that adds
identity, authorization, rate limiting, cost limits, abuse monitoring, and
data-retention decisions. A warning banner alone is not an adequate control.

## Review triggers

Review and version this threat model when any of the following changes:

- a new provider, tool, external side effect, upload path, or data store;
- authentication, tenant identity, or authorization semantics;
- L1 enforcement policy or cohort thresholds;
- streaming transport or terminal-event behavior;
- provider/trace data payloads or retention configuration;
- public demo exposure, deployment platform, or network boundary;
- a security incident, advisory, or material benchmark result.

Security reports should follow [the security policy](../SECURITY.md).

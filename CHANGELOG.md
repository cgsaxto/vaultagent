# Changelog

All notable changes to VaultAgent will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project intends to follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) from its first public
release.

## [Unreleased]

### Added

- Tamper-evident SHA-256 / optional HMAC-SHA256 hash chaining for `audit_log`
  (`chain_seq`, `prev_hash`, `entry_hash` via Alembic revision `e7a1b2c3d4f5`
  and `src/vaultagent/security/audit_chain.py`) with PostgreSQL
  `pg_advisory_xact_lock` serialization and an offline forensic CLI verifier.
- Deterministic checksum-verified PII detection and redaction
  (`src/vaultagent/security/privacy.py`), Unicode format-character (`Cf`)
  normalization in `leak_rules.py`, and a 76-case offline evasion and privacy
  regression corpus (`tests/security/test_privacy_and_evasion_corpus.py`).
- A complete Simplified Chinese README with reciprocal language navigation,
  while keeping commands, configuration names, and security terminology aligned
  with the English source of truth.

### Changed

- The maintainer reference deployment moved from Railway to a replaceable
  Vercel frontend, Render Docker backend, and Neon PostgreSQL 17 + pgvector
  database. The encrypted Railway snapshot was restored and exact table-count
  parity was verified before its temporary database TCP proxy was removed.
- The frontend Node 24 engine range now accepts Vercel's Node 24.15 runtime;
  CI, development, and Docker remain pinned to Node 24.18.0.

### Operations

- Documented the tested point-in-time backup and PostgreSQL 17 restore
  rehearsal, provider-independent rollback boundaries, Render free-tier cold
  starts, and the absence of automated backup scheduling or an availability
  SLA.

### Security

- Remediated upstream Python and frontend dependency advisories in locked
  releases (`anyio` 4.14.2, `certifi` 2026.11.20, `pyasn1` 0.6.5, `urllib3`
  2.8.0; `next` and `@next/eslint-plugin-next` 16.5.0, `vitest` 4.1.12,
  `eslint` 10.16.0, `typescript-eslint` 8.74.0, `brace-expansion` 5.1.2,
  `sharp` 0.35.6, and patched transitive npm dependencies).

## [0.1.0] - 2026-08-09

### Added

- Three-layer agent security architecture: L1 input classification, L2
  tool-output auditing, and L3 rule plus cross-model output verification.
- Capability-based tool permissions and a fenced human-in-the-loop approval
  state machine.
- Next.js chat UI with distinct blocked, retracted, and verifier-degraded
  security-terminal states.
- Trace-independent security and token-usage events, canonical L1 shadow
  readiness reporting, and Railway deployment evidence.
- Deterministic GitHub CI for backend, frontend, dependency audits, complete
  Git-history secret scanning, workflow validation, and Docker images.
- Apache-2.0 licensing, security reporting policy, and contribution guidance.

### Changed

- Frontend runtime moved to pinned Node 24, Next.js 16, and React 19.
- Backend and frontend runtime images run as dedicated non-root users.
- Railway waits for successful GitHub CI and uses service-specific watch paths.
- SQL echo defaults off, dependency lifecycle scripts default off, and local
  tracing is explicitly opt-in for integration runs.

### Security

- Streaming security-terminal events now settle immediately, cancel the reader,
  retract untrusted text, and ignore all post-terminal events.
- Dependency advisories identified during release preparation were remediated;
  current npm and Python audit gates fail on new known vulnerabilities.
- Final publication audit upgraded `cryptography` to 50.0.0 and pinned fixed
  `brace-expansion`, `nanoid`, and PostCSS patch releases.
- Docker build contexts exclude `.env*`; CI and pre-commit scanning redact
  findings and fail closed.
- L1 remains shadow-only. It must not be represented as enforcing live traffic
  until the documented natural-cohort and human-review gates are met.
- L2 and L3 decisions now persist through request-local, scalar-only audit
  buffers; prompts, responses, scanner reasons, tainted snippets, and provider
  exception bodies are excluded from security audit rows and logs.
- Tool outputs are sanitized before model context, observer notification, and
  database persistence, including approved HITL tools. Resumed approvals now
  run the same L3 final-output verification as an initial turn.
- Production retrieval now uses the configured database session factory and
  records the real tool-use correlation ID at Gate 2a.
- Langfuse instrumentation records lengths, field names, status, verdicts, and
  usage rather than prompt, tool input/output, or verifier-prompt content.
- L1 shadow rows retain content-free classification metadata and message
  length, not user text or model-generated reasons.

[Unreleased]: https://github.com/cgsaxto/vaultagent/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/cgsaxto/vaultagent/releases/tag/v0.1.0

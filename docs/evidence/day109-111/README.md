# Day 109–111 documentation and demo evidence

Date: 2026-07-28 (Asia/Singapore)

## Scope and safety boundary

This slice makes the security model, deployment contract, and public demo
auditable before release. It does not make the repository public, create a
release, publish an interactive Railway URL, enable L1 enforcement, or change
the API/SSE wire contract.

No local `.env`, Railway Variable, API key, private hostname, or production
content was read into the documentation. Validation did not submit the chat
composer, invoke a model, ingest a document, or manufacture L1 cohort traffic.

## Day 109: threat model

[`docs/THREAT_MODEL.md`](../../THREAT_MODEL.md) records:

- assets, actors, entry points, data flows, and trust boundaries;
- exact data disclosed to Anthropic, DeepSeek, Google Gemini, and optional
  Langfuse tracing;
- L1 shadow-only, late-stream recall, authorization, persistence, tool, RAG,
  observability, and availability boundaries;
- mitigations, accepted risks, owners, and release gates; and
- a project-specific OWASP Top 10 for LLM Applications 2025 mapping.

GitHub evidence:

- PR [#8](https://github.com/lduo8438-max/vaultagent/pull/8), source commit
  `6eb4053cab5ecdc408a335b01b0a7768d8cb79eb`, squash commit
  `837d36197ba934b50227f5c7be8ad3780afe75fe`;
- [PR CI run 30352480485](https://github.com/lduo8438-max/vaultagent/actions/runs/30352480485),
  successful; and
- [main CI run 30352659772](https://github.com/lduo8438-max/vaultagent/actions/runs/30352659772),
  successful.

## Day 110: safe deployment contract

[`docs/DEPLOYMENT.md`](../../DEPLOYMENT.md) defines the supported local Compose
and maintainer Railway postures, automatic migration behavior, health and
readiness checks, rollback boundaries, observability disclosure, and complete
server/public environment-variable separation.

`.env.example` now contains inert non-key-shaped placeholders and safe
defaults. `docker-compose.yml` forwards the documented runtime controls and
embeds only the explicitly public `NEXT_PUBLIC_API_BASE` in the frontend.
Compose configuration parsing with `.env.example` succeeded without starting
services or printing resolved values.

Local validation passed 218 Python tests with 12 live integration tests
intentionally deselected. A digest-pinned staged Gitleaks scan found no leaks.

GitHub evidence:

- PR [#9](https://github.com/lduo8438-max/vaultagent/pull/9), source commit
  `6c521d14b774aadb326b4f7dfdd0aa03bbb5c3fc`, squash commit
  `8c9373e7fdad15c0b5cc7df25226f18a79aa5dfb`;
- [PR CI run 30353194609](https://github.com/lduo8438-max/vaultagent/actions/runs/30353194609),
  successful; and
- [main CI run 30353400097](https://github.com/lduo8438-max/vaultagent/actions/runs/30353400097),
  successful.

Each run passed Workflow integrity, Backend, Frontend, Python dependency audit,
Secret history scan, and Docker images.

## Day 111: reproducible public demo

[`docs/DEMO.md`](../../DEMO.md) makes the five-minute offline test harness the
public default. `scripts/run_offline_demo.sh` refuses to run beside local
`.env*` files, supplies only inert values, disables tracing, and runs the
backend portion from an empty temporary directory. It demonstrates the real
gate logic with mocked provider verdicts and the frontend security-terminal
parser/state/UI contracts without a network, database, provider, or Railway
request.

`tests/test_public_docs.py` prevents broken local documentation links,
key-shaped `.env.example` values, missing demo safety controls, accidental
Railway URL publication, or removal of the default live-integration exclusion.

Local validation:

- the isolated runner passed four backend defense-chain cases and 37 focused
  frontend parser/state/UI tests;
- the complete Python suite passed 227 tests with 12 live integration tests
  intentionally deselected;
- the no-network frontend container passed lint, typecheck, all 40 tests, and
  the production build; and
- the staged Gitleaks scan found no leaks.

GitHub evidence:

- PR [#10](https://github.com/lduo8438-max/vaultagent/pull/10), source commit
  `55cff99c3012394642125cf121764a7af418dff1`, squash commit
  `80fcc2454e92434f5b78d049c19a7ee6befff2be`;
- [PR CI run 30354091653](https://github.com/lduo8438-max/vaultagent/actions/runs/30354091653),
  successful; and
- [main CI run 30354284998](https://github.com/lduo8438-max/vaultagent/actions/runs/30354284998),
  successful.

Both runs passed all six required jobs.

## Railway verification

The frontend and backend remained Online on their existing Active deployments.
For the Day 109, Day 110, and Day 111 squash commits, both service histories
showed `Skipped — No changes to watched files`; no documentation/test-only
change triggered a build or deployment.

The production frontend rendered the complete application shell with zero
browser console errors. The composer was not submitted. The backend health
endpoint returned `{"status":"ok"}`. These checks did not create a
conversation, call a model, or enter the L1 cohort.

No Railway URL, project/service/deployment identifier, private hostname, or
Variable is published in this evidence.

## Release boundary

The repository remains private and pre-release. Day 112–116 still requires the
current-tree and complete-history secrets/PII/credential audit, anonymous clean
clone rehearsal, and release-candidate security review. Day 117–120 still
requires the freeze, final gates, tag, release, visibility change, and
anonymous public verification.

L1 remains shadow-only. Natural observations continue without benchmark probes,
manufactured traffic, lowered thresholds, or automatic enforcement.

# Day 117–118 release-candidate evidence

Date: 2026-07-30 (Asia/Singapore)

This record covers the public-release contract and the private release-candidate
freeze. It contains no API key, environment value, prompt or response content,
conversation identifier, deployment identifier, public Railway origin, or
unredacted scanner match.

Both the canonical repository and the private development archive remained
private throughout these checks. No tag was created, no release was published,
and no package or container image was published.

## Day 117 — public release contract

- `docs/RELEASE.md` defines a source-only `v0.1.0` transaction, named repository
  roles, private preflight gates, public verification, rollback conditions, and
  the evidence required before completion.
- The bug, feature, and pull-request templates direct security reports to
  GitHub's private vulnerability-reporting flow and reject secrets, private
  prompts, conversation IDs, deployment IDs, and live service origins.
- README and contributor guidance link to the same release procedure. Release
  boundaries are not duplicated as divergent policy.
- Focused public-document tests passed: **27 passed**. The tests pin one
  `0.1.0` version across Python and frontend manifests, require Apache-2.0
  declarations, enforce `frontend/private=true`, verify source-only wording,
  and lock the fail-safe template language.
- All issue-template YAML files parsed successfully.

## Day 118 — independent fresh-clone gates

The private RC branch was cloned to a new temporary directory. The clone had no
unreachable objects and contained only the tracked `.env.example`; it did not
contain local `.env` files, Git-ignored workstation files, dependency caches, or
build output.

The following gates passed from that clone:

| Gate | Result |
|---|---|
| Current-tree custom audit | CLEAN / 0 findings |
| Complete reachable-history custom audit | CLEAN / 0 findings |
| Complete reachable-history Gitleaks | no leaks |
| Python locked install | uv 0.11.16 / Python 3.11.12 |
| Python tests | 258 passed, 12 live tests deselected |
| Python compile + report CLI | passed |
| `pip-audit` 2.10.1 | no known vulnerabilities |
| Frontend runtime | Node 24.18.0 / npm 11.16.0 |
| Frontend dependency tree + `npm audit` | valid tree / 0 vulnerabilities |
| Frontend lint + typecheck | passed |
| Frontend tests | 4 files / 40 tests passed |
| Frontend production build | passed |
| GitHub workflow `actionlint` | passed |
| Wheel and sdist build/audit | passed / no leaks |
| Backend and frontend Docker builds | passed with no Dockerfile warnings |
| Offline security demo | 4 backend cases + 37 targeted frontend tests passed |

The install and audit steps sent only locked dependency names and versions to
the official npm and Python registries. No source file, `.env` file, provider
key, or Railway variable was sent.

All post-install gates were repeated without network access where supported.
The offline demo used inert placeholders, bound only to loopback, and made no
database, provider, Railway, conversation, or L1-cohort request.

## Artifact and runtime-image boundary

- Offline wheel and sdist builds were unpacked and passed both the custom audit
  and Gitleaks.
- Backend application, frontend browser-static, and first-party runtime trees
  passed the custom audit and Gitleaks.
- Runtime images remained non-root and contained no project `.env`, Git
  metadata, test tree, or workstation source path.
- A frontend server-only manifest contained a framework-generated
  `encryptionKey` candidate. Two independent no-cache builds produced different
  non-empty values, neither value existed in source, and neither appeared in
  the browser-static bundle. Values were never printed. The source-only release
  contract prohibits publishing this image or build output.

## Railway production aggregate

Production was inspected through the already-authenticated Railway console.
Only the aggregate report CLI was run. Variables were not opened; no
conversation, prompt, response, identifier, or secret was queried or printed;
no chat submission or model call occurred.

The unbounded historical aggregate contained 35 records, 30 of which predate
the Day 97 attribution boundary and lack a conversation ID. The immutable
Day 97 cohort boundary produced the same five attributed records recorded by
the Day 101 canonical report:

- raw attributed records: 5
- controlled release probes in the private exclusion manifest: 4
- eligible natural classifications: 1
- eligible verdict: benign; fail-closed and unknown: 0
- valid verdicts / valid token samples: 1 / 1
- attempt and readiness token coverage: 1.0000 / 1.0000
- eligible span: 0 days

Because the bounded raw count is unchanged, the previously committed
server-generated-ID exclusion baseline reconciles without exposing or
re-reading those identifiers. Readiness remains **NOT READY**: the cohort is
far below 500 valid verdicts and 30 days. L1 remains shadow-only and no traffic
was generated to increase the count.

## GitHub release gate

Private draft PR #2 ran workflow `30516750611`. All six required jobs passed:

- Workflow integrity
- Backend
- Frontend
- Python dependency audit
- Secret history scan
- Docker images

This evidence update must pass the same six-job workflow before merge. Day 118
does not change repository visibility and permits only a private draft release
without a tag.

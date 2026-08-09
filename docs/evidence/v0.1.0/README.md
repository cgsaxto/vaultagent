# v0.1.0 public-source release evidence

Date: 2026-08-09 (Asia/Singapore)

This record contains only redacted, reproducible release results. No `.env`
content, provider key, Railway Variable/origin, production prompt/response,
conversation identifier, deployment identifier, or matched scanner value was
read or copied into the evidence.

## Publication preflight

- The canonical and frozen archive repositories were private during preflight;
  the archive push URL was disabled, the canonical remote exposed only `main`,
  and no local or remote version tag existed.
- The prepared `v0.1.0` GitHub Release remained an unpublished draft with no
  assets. No package-registry artifact, image, build output, log, or hosted-demo
  link was attached.
- Current-tree and complete-history redacted audits were `CLEAN`; complete
  history Gitleaks found no leak. Both local environment files were checked by
  path/permission only, remained ignored, and had mode `0600`.
- The production L1 report was not stimulated. L1 remained shadow-only and the
  previously recorded natural cohort remained `NOT READY`.

## Final dependency review

The 2026-08-09 registry audit found newly published advisories after the
private RC freeze. They were treated as release blockers rather than ignored:

- Python `cryptography` moved from 49.0.0 to 50.0.0 for
  `PYSEC-2026-3552`.
- Frontend overrides pin `brace-expansion` 5.0.9 and `nanoid` 3.3.18.
- Direct and Next-overridden PostCSS moved from 8.5.22 to 8.5.26 for
  `GHSA-fxqj-rqcc-2cmp`.

The refreshed frozen graphs report no known vulnerability from pip-audit or
npm audit. No audit exclusion, severity downgrade, lifecycle script, or forced
major upgrade was used.

## Local release gates

- Python: frozen lock, **271 passed / 12 deselected**, compileall, and report
  CLI passed with `cryptography` 50.0.0.
- Frontend: pinned Node 24.18.0/npm 11.16.0 dependency tree, audit, lint,
  typecheck, **40 tests**, and a network-disabled production build passed on
  the same Linux/AMD64 platform used by GitHub CI.
- Backend and frontend Dockerfile checks reported no warning; both runtime
  images built and retained their dedicated non-root users.
- Wheel/sdist, backend first-party files, and frontend browser-static files
  passed the redacted directory audit and network-disabled Gitleaks scan.
- Publication metadata tests enforce the release date, stable public wording,
  source-only boundary, L1 limitation, vulnerability-reporting channel, and
  fixed dependency constraints.

## Public transaction and post-publication verification

- Private PR #5 and the independent post-merge `main` run each passed all six
  required CI jobs: Backend, Frontend, Python dependency audit, Secret history
  scan, Workflow integrity, and Docker images.
- Annotated tag `v0.1.0` resolves to the tested release commit. The GitHub
  Release is published, is not a prerelease, and contains zero assets.
- The canonical repository is public and unarchived. The frozen audit archive
  remains private and archived. Private vulnerability reporting is enabled.
- The active `Protect main` ruleset prohibits branch deletion and non-fast-
  forward updates and strictly requires the six CI contexts above.
- An unauthenticated clone with credential helpers disabled resolved the tag to
  the tested commit. It contained only `.env.example`; current-tree,
  complete-history, and Gitleaks scans were clean across all six reachable
  commits. README, LICENSE, SECURITY, CONTRIBUTING, and CHANGELOG were present.
- From that anonymous clone, frozen Python installation, **271 tests / 12
  deselected**, compileall, and the report CLI passed. Pinned Linux/AMD64 Node
  24.18.0/npm 11.16.0 installation, npm audit, lint, typecheck, **40 tests**, and
  a network-disabled production build passed. Both npm audit and pip-audit
  reported no known vulnerability.
- The source-only boundary held: the public release exposes no Railway origin,
  deployment/service/conversation identifier, production content, model key,
  database credential, build output, prebuilt image, or hosted-demo link.

## L1 release decision

The final production-console run was aggregate-only and generated no chat,
model, ingestion, or synthetic request. The bounded raw count remained **5**;
therefore the previously classified four controlled probes still leave **1**
natural eligible/valid benign verdict, zero failure, and readiness token
coverage `1.0000`. The cohort remains below both the 500-verdict and 30-day
policy-v1 gates, so the release decision is **NOT READY** and L1 remains
shadow-only. No traffic was manufactured for release readiness.

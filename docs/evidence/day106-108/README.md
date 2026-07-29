# Day 106–108 open-source governance evidence

Date: 2026-07-28 (Asia/Singapore)

## Scope and release boundary

This slice establishes the legal, package-metadata, and contributor-governance
baseline required before a public release. It does not make the repository
public, create a tag or GitHub Release, enable L1 enforcement, or change the
API/SSE contracts. No chat/model request or synthetic L1 cohort traffic was
generated.

The repository remains private and pre-release. `v0.1.0` will not be created
until the Day 117–120 release-candidate gates pass.

## Legal and governance result

- `LICENSE` is byte-for-byte identical to the Apache Software Foundation's
  canonical Apache License 2.0 text at
  <https://www.apache.org/licenses/LICENSE-2.0.txt>.
- Python package metadata uses the SPDX expression `Apache-2.0`, includes the
  root license file in both wheel and source distributions, and exposes
  Repository, Issues, and Changelog URLs.
- Python author metadata contains only the public GitHub handle
  `lduo8438-max`; no personal email is published.
- The private frontend package is marked `Apache-2.0` in both
  `package.json` and the lockfile root entry.
- `SECURITY.md` defines the supported-version policy, responsible-disclosure
  process, response target, scope, exclusions, and product security
  boundaries. GitHub private vulnerability reporting becomes the sole public
  reporting channel when the repository is made public; there is deliberately
  no personal security email, bounty promise, or SLA.
- `CONTRIBUTING.md` defines frozen setup, mandatory local/CI gates, secret and
  production-data handling, PR/commit expectations, and the prohibition on
  manufacturing L1 cohort traffic. No CLA or DCO is claimed.
- `CHANGELOG.md` follows Keep a Changelog and Semantic Versioning conventions
  but contains only `[Unreleased]`; no release is represented as published
  before it exists.
- `README.md` links the governance documents, displays CI/license badges, and
  clearly identifies the repository as pre-release and L1 as shadow-only.

The supported package metadata follows the PyPA `pyproject.toml`
specification, including the SPDX license expression and included license
files:
<https://packaging.python.org/en/latest/specifications/pyproject-toml/>.
The future reporting workflow follows GitHub's private vulnerability reporting
model:
<https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository?apiVersion=2022-11-28>.

## Package and artifact verification

`uv build --no-sources` produced:

- `dist/vaultagent-0.1.0-py3-none-any.whl`
- `dist/vaultagent-0.1.0.tar.gz`

Inspection of both artifacts confirmed:

- metadata version `2.4`;
- author `lduo8438-max` and no `Author-email`;
- `License-Expression: Apache-2.0`;
- `License-File: LICENSE`;
- the expected public project URLs;
- a packaged `LICENSE` in both formats; and
- no `.env` file in the source distribution.

Adding `license-files = ["LICENSE"]` initially exposed a real container
integration defect: the backend builder copied `pyproject.toml` but not
`LICENSE`, so `uv sync` correctly failed closed. `Dockerfile` now copies
`LICENSE` into the builder metadata layer. The actual backend image then built
successfully. This avoids shipping package metadata that works locally but
breaks a clean production build.

## Local release gates

- Official license comparison: exact match.
- `uv lock --check` and frozen sync: passed; `uv.lock` unchanged.
- Python suite: 218 passed, 12 intentionally deselected integration tests.
- Python compile check and canonical-report CLI smoke: passed.
- `pip-audit` 2.10.1 against the hashed frozen production export: no known
  vulnerabilities.
- Frontend dependency installation used the required Node 24.18.0 / npm
  11.16.0 digest-pinned container. The host's unsupported Node 23 shell was not
  used and package engine requirements were not weakened.
- `npm ls --all`, `npm audit`, lint, typecheck, 40 tests, and the Next.js
  production build: passed. The source-validation container had no network,
  mounted project source read-only, and excluded `.env*`, `node_modules`, and
  `.next`.
- Backend and frontend `docker build --check`: no warnings.
- Actual backend and frontend images: built successfully.
- Backend runtime user: `vaultagent`; frontend runtime user: `nextjs`;
  frontend runtime Node version: `v24.18.0`.
- Full-history and staged Gitleaks scans: zero findings. The pre-commit hook and
  `git diff --check` passed.

Registry and vulnerability queries disclosed dependency names, locked
versions, and package hashes only. No source code, `.env`, model key, npm
credential, or Railway Variable was sent to a registry or audit service.

## GitHub validation

- PR #5:
  <https://github.com/lduo8438-max/vaultagent/pull/5>
- Source commit: `91348840a7fb1feaa1e683661744fea3f6f7bb9b`
- Squash merge on `main`:
  `78075a970bfcb1cd0e4fb988c1ae7dcb5b2d0209`
- PR CI:
  <https://github.com/lduo8438-max/vaultagent/actions/runs/30342152793>,
  successful from `2026-07-28T08:22:51Z` through
  `2026-07-28T08:25:23Z`.
- `main` CI:
  <https://github.com/lduo8438-max/vaultagent/actions/runs/30342408561>,
  successful from `2026-07-28T08:26:39Z` through
  `2026-07-28T08:29:05Z`.

Both runs passed all six jobs: Workflow integrity, Backend, Frontend, Python
dependency audit, Secret history scan, and Docker images.

## Railway deployment evidence

The governance change matched both services' established watch paths because
it changed frontend package metadata and backend package/Docker metadata.
During `main` run `30342408561`, both services visibly remained
`Waiting for CI`. They switched to `Building` only after all six jobs passed.

Final production deployments:

- frontend and backend: Active / deployment successful; exact production
  identifiers are retained in the maintainer's private release log;
- frontend `/`: rendered the complete application shell with zero browser
  console errors;
- backend `/health`: HTTP 200 with `{"status":"ok"}`.

The frontend check loaded the homepage only and did not submit the composer.
The backend check called only the public health endpoint. Neither check created
a conversation, invoked a model, or entered the L1 cohort.

The evidence itself was published through docs-only PR #6:
<https://github.com/lduo8438-max/vaultagent/pull/6>, squash commit
`b88a0686b24a2af91e8c27bf82df88858f9e8280`. Its final `main` workflow
<https://github.com/lduo8438-max/vaultagent/actions/runs/30343080759>
passed all six jobs from `2026-07-28T08:36:40Z` through
`2026-07-28T08:38:59Z`. Railway marked both service events
`Skipped — No changes to watched files`; the Active deployment IDs above
remained unchanged. This confirms that public governance documentation does
not consume production build resources or bypass the repository-wide CI gate.

## Explicitly deferred release work

- Day 109–111: threat model, deployment guide, demo/reproduction guide, model
  cost and benchmark-limit documentation.
- Day 112–116: current-tree and full-history secrets/PII/credential review,
  anonymous clean clone, clean-environment rehearsal, and release-candidate
  security scan. Historical commit author metadata is included in that audit;
  no history rewrite is authorized by this slice.
- Day 117–120: release freeze, final gates, `v0.1.0`, GitHub Release, repository
  visibility change, anonymous public verification, branch protection, and
  activation of GitHub private vulnerability reporting.

L1 remains shadow-only. Its natural cohort continues to accumulate without
manufactured traffic, benchmark probes, lowered thresholds, or automatic
enforcement.

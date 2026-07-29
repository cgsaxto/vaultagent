# Day 104–105 CI and deployment-gate evidence

Date: 2026-07-26 (Asia/Singapore)

## Scope and security boundary

This slice adds deterministic release gates and connects Railway deployment to
their result. It does not change the API/SSE contracts, security-terminal
semantics, L1 policy, or L1 enforcement state. No chat/model request or
synthetic L1 traffic was generated.

- Registry access disclosed dependency names and locked versions only.
- No command read a local `.env` file or Railway Variables.
- CI uses explicit non-secret test placeholders for the three model-key
  variables; it does not receive production model credentials.
- The frontend offline-build container excludes `.env*`, `node_modules`, and
  prior `.next` output before copying source. It runs with no network, a
  read-only root filesystem, all capabilities dropped, and disposable tmpfs
  work directories.

## GitHub CI contract

The workflow at `.github/workflows/ci.yml` runs on pushes and pull requests to
`main` with read-only repository permission, concurrency cancellation, job
timeouts, immutable action pins, and exact toolchain versions.

- Workflow integrity: digest-pinned actionlint with no network and a read-only
  workflow mount.
- Backend: Python 3.11 and uv 0.11.16; frozen lock verification and install,
  218 tests passed with 12 intentionally deselected integration tests,
  `compileall`, report CLI smoke, and unchanged-lock assertion.
- Frontend: Node 24.18.0 and npm 11.16.0; `npm ci --ignore-scripts`,
  dependency-tree validation, full audit, lint, typecheck, 40 tests, production
  build, and unchanged-lock assertion.
- Python audit: pip-audit 2.10.1 against a hashed, frozen production export with
  `--strict`, `--disable-pip`, and the PyPI vulnerability service.
- Secret history scan: digest-pinned Gitleaks over complete Git history with
  redaction, no network, a read-only repository mount, and strict failure.
- Docker: parser checks, actual backend/frontend image builds, a separate
  network-disabled frontend source build, and exact non-root runtime-user
  assertions (`vaultagent` and `nextjs`).

Scanner-image pulls retry at most three times and then fail closed. This
bounded retry was added after the deliberate cold-cache run exposed a transient
Docker Hub timeout; scanner failure is never converted into a pass.

## Dependency and secret results

- `npm audit`: zero known vulnerabilities.
- `pip-audit`: zero known vulnerabilities after updating the locked production
  graph to cryptography 49.0.0, fastapi 0.140.0, pyasn1 0.6.4,
  pydantic-settings 2.14.2, and starlette 1.3.1.
- Full-history Gitleaks scan: zero findings across 137 commits at the time of
  the local release scan.
- Both `.dockerignore` files exclude every `.env*` file from build contexts.
- Backend dependencies still install with `uv sync --offline` inside the image.
  Railway's Dockerfile parser does not support per-instruction `RUN
  --network=none`, so the frontend source is independently built with
  `docker run --network none` before the production image build.

## Private-development GitHub runs

The cold-cache review, cached review, Railway compatibility review, and final
main validation all passed the same six required jobs. Exact PR, commit, and
workflow links belong to the private development archive and are intentionally
not published in the clean public-source repository.

## Railway deployment gate

Wait for CI is enabled for both services. The frontend watches `/frontend/**`.
The backend watches:

- `/src/**`
- `/alembic/**`
- `/alembic.ini`
- `/Dockerfile`
- `/.dockerignore`
- `/docker-entrypoint.sh`
- `/pyproject.toml`
- `/uv.lock`
- `/day80_l1_shadow_observation_report.py`

The backend healthcheck remains `/health`. Both services visibly remained
`Waiting for CI` while the final private-development main workflow was in
progress. They switched to `Building` only after all six jobs completed
successfully.

Final production deployments:

- frontend and backend: Active / deployment successful; exact production
  identifiers are retained in the maintainer's private release log.
- frontend `/`: HTTP 200.
- backend `/health`: HTTP 200.

The subsequent docs-only validation passed the same six-job main workflow.
Railway marked both service events `Skipped — No changes to watched files`;
the Active deployment IDs above remained unchanged. This confirms the watch
paths suppress documentation-only builds without weakening CI.

Two earlier frontend deployment failures were traced to Railway rejecting the
Dockerfile instruction flag `RUN --network=none`. Their exact identifiers are
retained in the private release log. The final design preserves offline
source-build proof without using that unsupported syntax.

## Known platform limitation

GitHub returned HTTP 403 when branch protection was requested for this private
repository: the current account plan requires GitHub Pro or a public
repository. The repository remains private intentionally; making it public
before the Day 112–120 history/security and release work would violate the
release plan. Required `main` checks must therefore be enabled immediately
before the Day 120 public release. Until then, Railway's Wait for CI setting
prevents a failed `main` workflow from deploying, and all project changes
continue through reviewed, green pull requests.

L1 remains shadow-only and its natural cohort continues without manufactured
traffic.

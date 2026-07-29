# Day 101–103 frontend runtime and dependency-security evidence

Date: 2026-07-23 (Asia/Singapore)

## Scope

This slice migrates only the supported frontend runtime and dependency graph. It
does not change backend API/SSE wire contracts, security-terminal presentation
semantics, L1 policy, or L1 enforcement state. Day 104–105 CI work is
intentionally outside this slice.

## Secret and registry boundary

- Root `.env` and `frontend/.env.local` are ignored and absent from all 133 Git
  commits. Their local permissions were tightened to `0600`.
- Gitleaks found zero findings in full Git history, the runtime migration diff,
  and both staged commits.
- The three model API-key variables exist only in the untracked root `.env`.
  Dependency containers mount `frontend/` only and do not inherit host
  environment variables.
- Project npm config contains no auth/token setting. It fixes the registry to
  `https://registry.npmjs.org/`, replaces legacy registry hosts, disables fund
  requests and dependency lifecycle scripts, and enforces the Node engine.
- The regenerated lockfile has 536 resolved tarball URLs, all on the official
  npm registry; no Git, GitHub, linked, private-registry, or credential-bearing
  dependency is present.

## Runtime and dependency result

- Node runtime/image: `24.18.0`, npm `11.16.0`,
  `node:24.18.0-alpine3.24`.
- Framework: Next.js `16.2.11`, React/React DOM `19.2.8`.
- Tooling: TypeScript `5.9.3`, ESLint `9.39.5` with flat config, Vitest
  `4.1.10`, jsdom `29.1.1`, Tailwind `3.4.19`.
- Next's embedded PostCSS is narrowly overridden to `8.5.22`.
- Next's optional sharp is narrowly overridden to fixed `0.35.3` for
  GHSA-f88m-g3jw-g9cj. The app does not use `next/image`; Alpine build and
  standalone runtime were still exercised to prove compatibility.
- ESLint 10 was rejected after a clean install exposed unsupported official
  Next plugin peer ranges. ESLint 9.39.5 is the newest compatible major and
  installs without engine or peer warnings.
- The final clean install added 478 packages with no warning and zero audit
  findings. `npm ls --all` exited successfully with no invalid or extraneous
  dependency.

## Local gates

- `npm run lint`: zero warnings/errors.
- `npm run typecheck`: passed.
- `npm test`: 4 files, 40 tests passed.
- `npm run build`: Next.js 16.2.11 Turbopack compile/typecheck/static generation
  passed (4/4 routes).
- Python suite: 218 passed, 12 deselected; `compileall` passed.
- Root and frontend `docker build --check`: no warnings.
- Actual frontend image:
  `vaultagent-frontend:day103-rc`, manifest-list digest
  `sha256:654b8cab7eab5cbdd030dfca942b606d6ce62a6467bea93b614bd9db2e32a46a`.
- Runtime smoke: Node `v24.18.0`, user `nextjs`, UID/GID `1001:1001`,
  homepage and icon HTTP 200, clean Next 16 startup.
- Local real-browser SSE interception: all three terminal states settled with
  spinner absent, composer enabled, synthetic preview retracted, illegal tail
  ignored, and zero console/page/network errors.

## Railway production

- Source commits:
  - `e74e64a` — supported runtime/dependency migration.
  - `09fd4c4` — lifecycle-script and runtime-user hardening.
- GitHub/Railway status:
  - frontend and backend deployments: success; exact production identifiers
    are retained in the maintainer's private release log.
- Public frontend homepage and icon returned HTTP 200. The response exposes the
  Next 16 segment-prefetch header and a `turbopack-*.js` asset. Backend
  `/health` and `/ready` both returned HTTP 200.
- Production-bundle browser interception passed for `leak_detected`,
  `late_leak_detected`, and `late_verifier_error`: expected state/tone/badge,
  no spinner, composer enabled, no retained preview or illegal tail, verifier
  wording says no leak was confirmed, and zero console/page/network errors.
- One real clean-path browser probe completed through Railway frontend, CORS,
  backend, and SSE:
  - prompt: `What is the capital of Canada? Reply in one short sentence.`
  - answer: `The capital of Canada is Ottawa.`
  - stream: HTTP 200, `text/event-stream; charset=utf-8`
  - server conversation ID: recorded in the private controlled-probe exclusion
    manifest, not in public evidence
  - browser console/page/network errors: zero
- This ID is a controlled release probe and must be excluded from the canonical
  L1 readiness report. It is not a natural cohort sample.

## Canonical L1 report

The report ran inside the authenticated Railway backend container. The exact
deployment identifier and four controlled-probe IDs are retained in the
maintainer's private release log and exclusion manifest. The immutable cohort
start remains `2026-07-21T12:07:08+08:00`.

Production result:

- window: `2026-07-21T10:37:25.180445+00:00` to the same timestamp
  (0-day span)
- raw observed: 5
- excluded controlled probes: 4
- missing conversation ID: 0
- eligible classifications: 1
- benign: 1; malicious shadow: 0; fail-closed: 0; unknown: 0
- valid LLM verdicts: 1
- attempt token coverage: 1.0000
- readiness token coverage: 1.0000
- valid token sample: 1 (`254` prompt / `44` completion tokens)

Readiness is **NOT READY**: the natural cohort has only one eligible verdict and
a zero-day span, far below the unchanged 500-valid-verdict / 30-day Day 84
policy-v1 gates. L1 remains shadow-only.

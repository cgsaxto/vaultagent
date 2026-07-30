# Contributing to VaultAgent

Thank you for helping improve VaultAgent. Security-relevant control flow is
kept explicit and testable, so changes should be narrow, evidence-backed, and
honest about production boundaries.

## Before opening work

- Use an issue for ordinary bugs, features, and documentation proposals once
  the repository is public.
- Do not use a public issue for a suspected vulnerability. Follow
  [SECURITY.md](SECURITY.md).
- Keep the L1 policy unchanged unless a proposal explicitly addresses the
  pre-committed readiness gates. Do not create traffic to increase cohort
  counts.

## Development setup

Requirements:

- Python 3.11
- uv 0.11.16
- Node.js 24.18.0
- npm 11.16.0
- Docker with Compose

Install the locked dependencies:

```bash
uv lock --check
uv sync --frozen --all-groups

cd frontend
npm ci --ignore-scripts
cd ..
```

Use `.env.example` only as a template. Never commit `.env*`, credentials, real
provider responses, production logs, database exports, or personal data.

## Required local checks

Backend:

```bash
python3 scripts/audit_public_release.py current
uv run pytest -q
uv run python -m compileall -q src alembic day80_l1_shadow_observation_report.py
uv run python day80_l1_shadow_observation_report.py --help
git diff --exit-code -- uv.lock
```

Frontend:

```bash
cd frontend
npm ls --all
npm audit --audit-level=low
npm run lint
npm run typecheck
npm test
NEXT_PUBLIC_API_BASE=https://backend.invalid npm run build
git diff --exit-code -- package-lock.json
cd ..
```

Docker:

```bash
docker build --check --file Dockerfile .
docker build --check --file frontend/Dockerfile frontend
docker build --tag vaultagent-backend:local --file Dockerfile .
docker build \
  --build-arg NEXT_PUBLIC_API_BASE=https://backend.invalid \
  --tag vaultagent-frontend:local \
  --file frontend/Dockerfile \
  frontend
```

Do not attach a host-generated `frontend/.next/standalone` directory to a
release. It contains the absolute build root. The Dockerfile's fixed `/app`
build is the reviewed artifact path.

GitHub CI additionally runs pip-audit, a complete-history Gitleaks scan,
the redacted current-tree release audit, workflow lint, an offline frontend
source build, and non-root runtime checks.
A pull request is not ready to merge until all six CI jobs pass.
The maintainer's source-release sequence and rollback rules are documented in
[the release procedure](docs/RELEASE.md).

## Change requirements

- Branch from current `main`; keep one independently reviewable concern per
  pull request.
- Prefer Conventional Commit subjects such as `feat:`, `fix:`, `test:`,
  `docs:`, `chore:`, or `ci:`.
- Add deterministic tests for behavior changes and update public documentation
  in the same pull request.
- Preserve backend SSE wire compatibility unless the change explicitly defines
  and tests a migration.
- Do not weaken fail-closed security-terminal handling, HITL side-effect
  fencing, audit attribution, or secret scanning to make a test pass.
- Do not add production-only test endpoints or client-controlled flags that can
  hide traffic from readiness reporting.

If a controlled Railway release probe is necessary, use the minimum safe
request, record its server-generated conversation ID, add it to the canonical
report exclusion set, and never count it as a natural cohort observation.

## Pull requests

Describe:

- the problem and intended behavior;
- security and privacy impact;
- compatibility or migration impact;
- tests and commands run;
- deployment or rollback considerations; and
- any remaining limitation.

Do not paste secrets, unredacted production output, or sensitive screenshots
into a pull request.

## License

No Contributor License Agreement or Developer Certificate of Origin sign-off is
required for this initial release. By intentionally submitting a contribution
for inclusion, you agree that it is licensed under the
[Apache License 2.0](LICENSE), consistent with section 5 of that license.

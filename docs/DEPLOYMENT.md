# VaultAgent deployment guide

Status: pre-release reference

Last verified: 2026-07-28

## Supported posture

VaultAgent supports:

- a single-operator local Docker Compose environment; and
- a maintainer-controlled Railway reference deployment used for release
  validation.

It does not currently provide authentication, tenant isolation, API rate
limits, provider-budget enforcement, backups, disaster recovery, or an
availability SLA. Do not expose the chat API as an anonymous public service.
The maintainer's interactive Railway URL is deliberately not published.

Read the [threat model](THREAT_MODEL.md) before selecting data or enabling
observability.

## Local Docker Compose

### Requirements

- Docker with Compose v2;
- credentials for Anthropic, Google Gemini, and DeepSeek; and
- enough local capacity to run the backend, frontend, and Postgres/pgvector
  containers.

The repository's development toolchain is Python 3.11, uv 0.11.16,
Node.js 24.18.0, and npm 11.16.0. Host installations of those tools are not
required for the Compose quick start.

### Configure without exposing secrets

```bash
cp .env.example .env
chmod 600 .env
```

Replace only:

- `ANTHROPIC_API_KEY`;
- `GEMINI_API_KEY`;
- `DEEPSEEK_API_KEY`; and
- both occurrences of the local database password.

`READ_FILE_ALLOWED_ROOT=data` is a portable repository-relative default. The
Compose backend mounts `./data` read-only at `/app/data` and overrides the
container setting accordingly. Do not place credentials, customer files, or
other unreviewed data in that directory.

Use a unique, randomly generated database password. Do not paste `.env`
content into issues, pull requests, screenshots, shell transcripts, or demo
recordings. `.env` is ignored by Git and both Docker build contexts.

The model base URLs in `.env.example` are public endpoints, not secrets.
Change them only when intentionally using a reviewed relay. A relay receives
the corresponding model traffic and becomes an additional trust boundary.

### Build and start

```bash
docker compose up --build -d
docker compose ps
```

The backend entrypoint runs `alembic upgrade head` on every container start and
starts Uvicorn only if migration succeeds. Do not run a separate "first start"
migration step. Re-running `alembic upgrade head` is harmless but unnecessary.

Do not publish a host-generated `frontend/.next/standalone` directory. Next.js
records its absolute build root in server-only output. Build release and
Railway artifacts through `frontend/Dockerfile`, whose fixed `/app` build root
avoids publishing a maintainer workstation path. A source release does not
include prebuilt container images.

Verify without making a model request:

```bash
curl --fail http://localhost:8000/health
curl --fail http://localhost:8000/ready
```

- `/health` proves that the backend process is serving.
- `/ready` also executes a database query and returns HTTP 503 when Postgres is
  unavailable.

Open `http://localhost:3000` only after both checks pass. Loading the page does
not call a model. Submitting the composer does.

### Optional synthetic RAG sample

The sample document is non-sensitive and mounted read-only at `/app/docs`.
Ingestion calls Gemini embeddings and therefore consumes the operator's
provider quota:

```bash
docker compose exec backend python -m vaultagent.cli /app/docs/sample.md
```

Do not ingest production, customer, personal, regulated, or secret documents.
There is no tenant/document authorization layer.

### Logs and tracing

`DB_ECHO=false` is the safe default. SQL echo can include bound user or audit
content and should be enabled only for isolated local debugging.

`LANGFUSE_ENABLED=false` is the safe default. If enabled with both Langfuse
credentials, traces include content-free operational metadata:

- message counts and input-field names;
- query/response lengths, status, and security verdicts; and
- provider token usage where available.

Prompt, response, tool input/output, and verifier-prompt text are not attached
to traces. Enabling tracing remains an external metadata-disclosure decision.
Trace delivery fails open so a Langfuse outage does not stop chat.

### Stop and remove local data

Stop containers while retaining the database volume:

```bash
docker compose down
```

Removing the Compose volume permanently deletes local conversations, audit
rows, approvals, documents, and embeddings. Do this only when that data is no
longer needed:

```bash
docker compose down --volumes
```

## Environment variable contract

### Server-only variables

| Variable | Required | Default / purpose | Secret |
|---|---:|---|---:|
| `ANTHROPIC_API_KEY` | yes | Primary Claude agent | yes |
| `ANTHROPIC_BASE_URL` | no | `https://api.anthropic.com` | no |
| `ANTHROPIC_MODEL` | no | `claude-sonnet-4-6` | no |
| `GEMINI_API_KEY` | yes | Embeddings and L3 verifier | yes |
| `DEEPSEEK_API_KEY` | yes | L1 and L2 classification | yes |
| `DEEPSEEK_BASE_URL` | yes | OpenAI-compatible provider endpoint | no |
| `DATABASE_URL` | yes | Async PostgreSQL connection URL | contains secret |
| `APP_ENV` | no | `development` in template | no |
| `LOG_LEVEL` | no | `INFO` | no |
| `JSON_LOGS` | no | `true` | no |
| `DB_ECHO` | no | `false`; may expose bound data when true | no |
| `READ_FILE_ALLOWED_ROOT` | no | `data`; local-file sandbox root | path may be sensitive |
| `PROMPT_CACHE_TOOLS_BREAKPOINT_ENABLED` | no | `true` | no |
| `CORS_ALLOWED_ORIGINS` | production | Comma-separated exact frontend origins | no |
| `HITL_APPROVAL_TTL_SECONDS` | no | `300` | no |
| `HITL_INFLIGHT_TTL_SECONDS` | no | `60` | no |
| `LANGFUSE_ENABLED` | no | `false` in template | no |
| `LANGFUSE_PUBLIC_KEY` | when enabled | Langfuse project identifier | sensitive |
| `LANGFUSE_SECRET_KEY` | when enabled | Langfuse credential | yes |
| `LANGFUSE_HOST` | no | `https://cloud.langfuse.com` | no |
| `SYSTEM_PROMPT` | no | Built-in security-focused prompt | may be sensitive |
| `HTTPS_PROXY` / `https_proxy` | no | Optional Anthropic transport proxy | may contain secret |
| `PORT` | platform | Backend listener, default `8000` | no |

`POSTGRES_PASSWORD` is consumed by Compose to create the local database and
construct the backend container's internal `DATABASE_URL`. The host-side
`DATABASE_URL` in `.env` is for commands run outside the container.

The local Compose template does not forward `SYSTEM_PROMPT`, `HTTPS_PROXY`, or
`PORT`. Supply those only in a reviewed direct-runtime or platform
configuration when they are intentionally needed.

### Public frontend build variable

| Variable | Required | Purpose |
|---|---:|---|
| `NEXT_PUBLIC_API_BASE` | production | Absolute public backend origin embedded in the browser bundle |

Every `NEXT_PUBLIC_*` value is visible to anyone who downloads the frontend.
Never put an API key, database credential, Railway token, Langfuse secret, or
private internal hostname in it. Changing `NEXT_PUBLIC_API_BASE` requires a new
frontend build; changing it only at container runtime does not rewrite an
already built bundle.

## Railway reference deployment

The current topology uses one production environment with three services:

```text
frontend (Next.js) ──HTTPS/SSE──> backend (FastAPI) ──private network──> pgvector
                                      │
                                      ├── Anthropic
                                      ├── DeepSeek
                                      ├── Google Gemini
                                      └── Langfuse (optional)
```

Do not copy values out of Railway Variables into repository files or
screenshots. Configure each secret directly in the appropriate backend or
database service.

### Database service

- Use a reviewed `pgvector/pgvector:pg16` image and pin it by digest;
  `docker-compose.yml` records the locally tested digest.
- Attach a persistent Railway volume to the PostgreSQL data directory.
- Keep the database on Railway's private network; do not create a public
  database domain.
- Generate a unique password and construct the backend `DATABASE_URL` from the
  private hostname.

This project does not yet define automated backups or a tested restore
procedure. Do not represent the Railway database as durable production storage
with recovery guarantees.

### Backend service

- Build context: repository root.
- Dockerfile: `/Dockerfile`.
- Runtime user: `vaultagent` (UID/GID 10001).
- Healthcheck path: `/health`.
- Required Variables: the three provider keys and `DATABASE_URL`.
- Set `APP_ENV=production`, `DB_ECHO=false`, and
  `CORS_ALLOWED_ORIGINS` to the exact frontend HTTPS origin.
- Keep `LANGFUSE_ENABLED=false` unless its data flow has been accepted.

The entrypoint applies migrations before accepting traffic. A migration failure
must fail the deployment rather than start against a partially migrated
schema.

### Frontend service

- Build context/root directory: `/frontend`.
- Dockerfile: `/frontend/Dockerfile`.
- Runtime user: `nextjs` (UID/GID 1001).
- Build variable: `NEXT_PUBLIC_API_BASE` set to the public backend HTTPS
  origin.
- No provider or database credential belongs in the frontend service.

The frontend and backend domains are operational details. Do not add the
interactive maintainer deployment to public README, demo, package metadata, or
release notes while runtime authentication and rate limits are absent.

### CI and watch paths

Enable Railway **Wait for CI** on both services. A matching source commit must
remain waiting until GitHub's complete CI workflow succeeds.

Frontend watch path:

```text
/frontend/**
```

Backend watch paths:

```text
/src/**
/alembic/**
/alembic.ini
/Dockerfile
/.dockerignore
/docker-entrypoint.sh
/pyproject.toml
/uv.lock
/day80_l1_shadow_observation_report.py
```

Documentation-only changes should produce `Skipped — No changes to watched
files` and leave the active deployment IDs unchanged. CI still runs for every
pull request and push to `main`.

### Deployment verification

The default release smoke is model-free:

1. confirm all six GitHub CI jobs succeeded;
2. confirm both matching services waited for CI before building;
3. verify the frontend root returns HTTP 200 and renders without console
   errors;
4. verify backend `/health` returns HTTP 200;
5. verify backend `/ready` returns HTTP 200; and
6. record deployment IDs and timestamps without recording Variables.

A live clean-path chat is optional, not part of the default health smoke. If a
maintainer intentionally runs one, record its server-generated
`conversation_id` and exclude it from the canonical L1 cohort report. Never
create attack or benchmark traffic to increase readiness counts.

## Rollback and credential response

For a code-only regression, select the last known-good Railway deployment only
after confirming its image and schema compatibility. Database migrations may
make application rollback unsafe; inspect the Alembic revisions before
rolling back an application version.

If a credential may have been exposed:

1. stop publishing or sharing the affected artifact;
2. revoke/rotate the credential at the provider first;
3. update the server-only deployment variable;
4. redeploy and verify only the health/readiness paths;
5. run the complete history and artifact scans; and
6. follow [SECURITY.md](../SECURITY.md) for disclosure.

Do not attempt to "fix" an exposed credential by deleting only the current
file. Git history, logs, screenshots, caches, and provider audit records must
also be considered.

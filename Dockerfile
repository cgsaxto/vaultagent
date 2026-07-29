# syntax=docker/dockerfile:1@sha256:87999aa3d42bdc6bea60565083ee17e86d1f3339802f543c0d03998580f9cb89
# Multi-stage Dockerfile for VaultAgent backend
# Stage 1: build — install deps with uv
FROM python:3.11.15-slim-trixie@sha256:db3ff2e1800a8581e2c48a27c3995339d47bdf046da21c7627accd3d51053a93 AS builder

COPY --from=ghcr.io/astral-sh/uv:0.11.16@sha256:440fd6477af86a2f1b38080c539f1672cd22acb1b1a47e321dba5158ab08864d /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ /app/src/
# Railway's Dockerfile parser rejects per-instruction RUN --network flags.
# uv's offline mode still guarantees that project installation cannot fetch.
RUN uv sync --frozen --no-dev --offline

# Stage 2: runtime
FROM python:3.11.15-slim-trixie@sha256:db3ff2e1800a8581e2c48a27c3995339d47bdf046da21c7627accd3d51053a93

RUN apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 vaultagent \
    && useradd --system --uid 10001 --gid vaultagent --home-dir /app --shell /usr/sbin/nologin vaultagent

WORKDIR /app

COPY --from=builder --chown=vaultagent:vaultagent /app/.venv /app/.venv
COPY --chown=vaultagent:vaultagent src/ /app/src/
COPY --chown=vaultagent:vaultagent alembic/ /app/alembic/
COPY --chown=vaultagent:vaultagent alembic.ini /app/alembic.ini
COPY --chown=vaultagent:vaultagent day80_l1_shadow_observation_report.py /app/day80_l1_shadow_observation_report.py
COPY --chown=vaultagent:vaultagent docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"

USER vaultagent
EXPOSE 8000
ENTRYPOINT ["/app/docker-entrypoint.sh"]

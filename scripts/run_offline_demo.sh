#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

shopt -s nullglob
environment_files=(
  "$repo_root"/.env*
  "$repo_root"/frontend/.env*
)
for environment_file in "${environment_files[@]}"; do
  if [[ -e "$environment_file" && "$(basename "$environment_file")" != ".env.example" ]]; then
    echo "Refusing to run: move local .env files out of the checkout first." >&2
    exit 2
  fi
done

if [[ ! -x "$repo_root/.venv/bin/python" ]]; then
  echo "Missing Python environment; run: uv sync --frozen --all-groups" >&2
  exit 2
fi
if [[ ! -d "$repo_root/frontend/node_modules" ]]; then
  echo "Missing frontend dependencies; run: cd frontend && npm ci --ignore-scripts" >&2
  exit 2
fi

demo_workdir="$(mktemp -d "${TMPDIR:-/tmp}/vaultagent-offline-demo.XXXXXX")"
trap 'rmdir "$demo_workdir"' EXIT

echo "1/2 Backend defense-chain demo (mocked provider responses; no network required)"
(
  cd "$demo_workdir"
  env \
    ANTHROPIC_API_KEY=offline-demo-placeholder \
    GEMINI_API_KEY=offline-demo-placeholder \
    DEEPSEEK_API_KEY=offline-demo-placeholder \
    DEEPSEEK_BASE_URL=http://127.0.0.1:1 \
    DATABASE_URL=postgresql+asyncpg://offline:offline@127.0.0.1:1/offline \
    LANGFUSE_ENABLED=false \
    "$repo_root/.venv/bin/python" -m pytest \
      -q -s "$repo_root/tests/security/test_full_pipeline_demo.py"
)

echo "2/2 Frontend security-terminal contract (parser, state, and UI)"
(
  cd "$repo_root/frontend"
  npm test -- lib/api.test.ts hooks/useStreamingChat.test.ts app/page.test.tsx
)

echo "Offline demo passed. No model, database, or Railway request was required."

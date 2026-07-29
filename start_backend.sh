#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$repo_root"
exec uv run uvicorn vaultagent.api.app:app --host 0.0.0.0 --port 8000

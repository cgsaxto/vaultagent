#!/bin/bash
set -e

echo "🔄 Running database migrations..."
alembic upgrade head

echo "✅ Migrations complete. Starting uvicorn..."
exec uvicorn vaultagent.api.app:app --host 0.0.0.0 --port "${PORT:-8000}"

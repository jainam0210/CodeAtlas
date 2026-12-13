#!/usr/bin/env bash
# `make dev`: FastAPI backend with reload on 127.0.0.1:8765 plus the Vite dev server on
# 127.0.0.1:5173 (which proxies /api to the backend). A fresh session token is generated
# for each run. Until `codeatlas serve` issues the session cookie (Phase 1), API routes
# answer 401/501; use `make dev-mock` to work on the UI against fixtures.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
token="$(uv run --quiet python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export CODEATLAS_SESSION_TOKEN="$token"

cd "$root"
uv run uvicorn --factory codeatlas.server.app:dev_app --host 127.0.0.1 --port 8765 \
  --reload --reload-dir codeatlas &
backend=$!
trap 'kill "$backend" 2>/dev/null || true' EXIT INT TERM

echo "Backend:  http://127.0.0.1:8765  (session token: $token)"
echo "Frontend: http://127.0.0.1:5173"
pnpm --dir frontend dev

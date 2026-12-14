#!/usr/bin/env bash
# `make dev`: FastAPI backend with reload on 127.0.0.1:8765 plus the Vite dev server on
# 127.0.0.1:5173 (which proxies /api and the /?token= session exchange to the backend). A
# fresh session token is generated for each run; open the printed frontend URL once to get
# the session cookie. Use `make dev-mock` to work on the UI against fixtures instead.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
token="$(uv run --quiet python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export CODEATLAS_SESSION_TOKEN="$token"

cd "$root"
uv run uvicorn --factory codeatlas.server.app:dev_app --host 127.0.0.1 --port 8765 \
  --reload --reload-dir codeatlas &
backend=$!
trap 'kill "$backend" 2>/dev/null || true' EXIT INT TERM

echo "Backend:  http://127.0.0.1:8765"
echo "Frontend: http://127.0.0.1:5173/?token=$token"
pnpm --dir frontend dev

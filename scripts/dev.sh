#!/usr/bin/env bash
# `make dev`: FastAPI backend with reload on 127.0.0.1:8765 plus the Vite dev server on
# 127.0.0.1:5173 (which proxies /api and the /?token= session exchange to the backend). A
# fresh session token is generated for each run; open the printed sign-in URL once to get
# the session cookie. It is printed last, after both servers are up, and again whenever the
# backend reloads. Use `make dev-mock` to work on the UI against fixtures instead.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
token="$(uv run --quiet python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export CODEATLAS_SESSION_TOKEN="$token"
export CODEATLAS_DEV_URL="http://127.0.0.1:5173/?token=$token"

cd "$root"
uv run uvicorn --factory codeatlas.server.app:dev_app --host 127.0.0.1 --port 8765 \
  --no-access-log --reload --reload-dir codeatlas &
backend=$!

port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

# Waits for both servers, lets their start-up output finish, then prints the URL below it.
announce() {
  for _ in $(seq 1 240); do
    if port_open 8765 && port_open 5173; then
      sleep 1
      printf '\n  ------------------------------------------------------------\n'
      printf '  CodeAtlas is ready. Sign in by opening:\n\n    %s\n\n' "$CODEATLAS_DEV_URL"
      printf '  (backend: http://127.0.0.1:8765)\n'
      printf '  ------------------------------------------------------------\n\n'
      return
    fi
    sleep 0.5
  done
  printf '\n  The servers did not start within 2 minutes; see the output above.\n' >&2
}
announce &
announcer=$!
trap 'kill "$backend" "$announcer" 2>/dev/null || true' EXIT INT TERM

# --clearScreen false: Vite must not wipe the backend's output or the sign-in URL.
pnpm --dir frontend exec vite --clearScreen false

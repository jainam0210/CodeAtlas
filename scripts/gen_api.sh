#!/usr/bin/env bash
# Regenerate the API contract artifacts from the FastAPI app:
#   frontend/src/api/openapi.json  (OpenAPI document)
#   frontend/src/api/schema.d.ts   (TypeScript types via openapi-typescript)
# With --check, regenerate into a temp dir and fail if the committed files differ.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
api_dir="$root/frontend/src/api"

if [[ "${1:-}" == "--check" ]]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  (cd "$root" && uv run --quiet python scripts/export_openapi.py --out "$tmp/openapi.json" >/dev/null)
  (cd "$root/frontend" && pnpm exec openapi-typescript "$tmp/openapi.json" -o "$tmp/schema.d.ts" >/dev/null)
  status=0
  for f in openapi.json schema.d.ts; do
    if ! cmp -s "$tmp/$f" "$api_dir/$f"; then
      echo "frontend/src/api/$f is out of date; run 'make api' and commit the result." >&2
      status=1
    fi
  done
  exit "$status"
fi

(cd "$root" && uv run --quiet python scripts/export_openapi.py --out "$api_dir/openapi.json")
(cd "$root/frontend" && pnpm exec openapi-typescript src/api/openapi.json -o src/api/schema.d.ts --silent)
echo "wrote frontend/src/api/schema.d.ts"

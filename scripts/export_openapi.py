"""Export the FastAPI OpenAPI document to frontend/src/api/openapi.json.

Usage:
    uv run python scripts/export_openapi.py [--out PATH] [--check]

``--check`` exits 1 if the committed file differs from the current contract.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from codeatlas.server.app import create_app

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "frontend" / "src" / "api" / "openapi.json"


def render() -> str:
    schema = create_app(session_token="openapi-export").openapi()
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true", help="Fail if --out is out of date")
    args = parser.parse_args()
    content = render()
    if args.check:
        current = args.out.read_text("utf-8") if args.out.exists() else ""
        if current != content:
            print(f"{args.out} is out of date; run `make api`.", file=sys.stderr)
            return 1
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(content, "utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

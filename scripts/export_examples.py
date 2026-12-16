"""Regenerate the sample exports in ``examples/`` (SPEC §18.6).

Clones Flask, HTTPX, Zod and Cobra at the commits pinned in
``evals/retrieval/repos.lock.json`` and this checkout at ``HEAD``, indexes each one with
embeddings off, and writes five exports as Markdown and JSON. The clones are only read,
with the git sandbox flags of SPEC §5.2. No AI provider is called.

    uv run python scripts/export_examples.py              # all five repositories
    uv run python scripts/export_examples.py flask cobra  # some of them
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from codeatlas.gitinfo.runner import run_git

ROOT = Path(__file__).resolve().parent.parent
PINS = ROOT / "evals" / "retrieval" / "repos.lock.json"
KINDS = ("overview", "architecture", "dependencies", "learning", "interview")
SELF = "codeatlas"


def checkout(name: str, pins: dict[str, dict[str, str]], target: Path) -> None:
    if name == SELF:
        # Our own repository, so a plain local clone is fine (the sandbox forbids file://).
        subprocess.run(
            ["git", "clone", "--quiet", "--no-hardlinks", str(ROOT), str(target)], check=True
        )
        return
    url = f"https://github.com/{pins[name]['repo']}"
    clone = ["clone", "--no-checkout", "--no-recurse-submodules", "--", url, str(target)]
    run_git(clone, cwd=None, timeout=600, clone=True)
    run_git(["checkout", "--detach", pins[name]["commit"]], cwd=target, timeout=120)


def codeatlas(env: dict[str, str], *args: str) -> str:
    command = [sys.executable, "-m", "codeatlas", *args]
    return subprocess.run(command, env=env, check=True, stdout=subprocess.PIPE, text=True).stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    pins = json.loads(PINS.read_text("utf-8"))["retrieval"]
    names = [*pins, SELF]
    parser.add_argument("repos", nargs="*", help=f"default: {' '.join(names)}")
    parser.add_argument("--out", type=Path, default=ROOT / "examples")
    args = parser.parse_args()
    unknown = set(args.repos) - set(names)
    if unknown:
        parser.error(f"unknown repositories: {', '.join(sorted(unknown))}")
    with tempfile.TemporaryDirectory(prefix="codeatlas-examples-") as tmp:
        env = {**os.environ, "CODEATLAS_HOME": f"{tmp}/home", "CODEATLAS_EMBEDDINGS": "off"}
        for name in args.repos or names:
            source = Path(tmp) / name
            checkout(name, pins, source)
            # "indexed <repo id>: +files ... in <seconds>"
            summary = codeatlas(env, "import", str(source))
            print(summary, end="")
            repo_id = summary.split()[1].rstrip(":")
            folder = args.out / name
            folder.mkdir(parents=True, exist_ok=True)
            for kind in KINDS:
                for fmt in ("md", "json"):
                    out = folder / f"{kind}.{fmt}"
                    codeatlas(
                        env, "export", repo_id, "--kind", kind, "--format", fmt, "--out", str(out)
                    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

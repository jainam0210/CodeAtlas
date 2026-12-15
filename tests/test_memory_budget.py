"""Indexing memory stays within a budget (DESIGN_DECISIONS "Indexing memory").

A generated repository of about 2,000 files is imported and fully indexed with the real
local embedding model, in a subprocess, as the server's job thread would. A psutil sampler
records the peak RSS of that process and of its parse workers. ``slow``: it downloads the
model on first use (cached in ``~/.cache/codeatlas-test-models``) and embeds every chunk.

Budgets: ``CODEATLAS_TEST_RSS_BUDGET_MB`` (indexing process, default 1536) and
``CODEATLAS_TEST_RSS_TOTAL_BUDGET_MB`` (process plus parse workers, default 2048).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import psutil
import pytest

MIB = 1024 * 1024
MODELS = Path.home() / ".cache" / "codeatlas-test-models"

DRIVER = textwrap.dedent(
    """
    import json, sys
    from pathlib import Path
    from codeatlas.config import AppConfig
    from codeatlas.indexing.jobs import register_repo, run_job
    from codeatlas.store import app_store

    home, root = Path(sys.argv[1]), sys.argv[2]
    config = AppConfig(home=home)
    conn = app_store.open_app(config.app_db)
    repo = register_repo(conn, config, path=root)
    run = app_store.create_run(conn, repo.id, "full")
    report = run_job(config, run.id)
    finished = app_store.get_run(conn, run.id)
    print(json.dumps({
        "status": finished.status,
        "error": finished.error,
        "peak_rss_mb": finished.peak_rss_mb,
        "files": report.files_total if report else 0,
        "embedded": report.embedded if report else 0,
        "embedding_model": report.embedding_model if report else None,
    }))
    """
)


def generate_repo(root: Path) -> int:
    """About 2,000 files: Python packages with re-export cycles, TS barrels, long chunks
    and Markdown. Returns the number of files written."""
    count = 0

    def write(path: str, text: str) -> None:
        nonlocal count
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, "utf-8")
        count += 1

    long_line = "    total = " + " + ".join(f"value_{i} * factor_{i}" for i in range(12)) + "\n"
    for p in range(40):
        pkg = f"app/pkg{p}"
        exports = [f"from .mod{m} import func{m}_0" for m in range(30)]
        write(f"{pkg}/__init__.py", "\n".join(exports) + "\nfrom .mod0 import *\n")
        for m in range(30):
            body = [
                f"from . import func{(m + 1) % 30}_0",
                f"from app.pkg{(p + 1) % 40} import func{m}_0 as other",
                "",
                "",
                f"class Model{m}:",
                "    def save(self, value):",
                "        return other(value)",
                "",
                "    def load(self):",
                "        return self.save(1)",
                "",
            ]
            body += [
                "",
                f"def func{m}_0(value):",
                f'    """Function of module {m} in package {p}."""',
                f"    return func{(m + 1) % 30}_0(value) + Model{m}().load()",
                "",
            ]
            if m % 10 == 0:  # a long function: one chunk far above the token cap
                body += ["", "def long_function(value):"] + [long_line] * 110 + ["    return total"]
            write(f"{pkg}/mod{m}.py", "\n".join(body) + "\n")
    for d in range(30):
        base = f"web/feature{d}"
        write(f"{base}/index.ts", "\n".join(f"export * from './part{i}';" for i in range(20)))
        for i in range(20):
            write(
                f"{base}/part{i}.ts",
                f"import {{ helper{(i + 1) % 20} }} from './index';\n"
                f"export function helper{i}(x: number): number {{\n"
                f"  return x > 0 ? helper{(i + 1) % 20}(x - 1) : {i};\n}}\n"
                f"export class Widget{i} {{\n  render(): number {{ return helper{i}(3); }}\n}}\n",
            )
    for n in range(2000 - count):
        write(f"docs/page{n}.md", f"# Page {n}\n\n" + "Some prose about the system. " * 40)
    return count


class TreeSampler:
    """Peak RSS of a process and of its children, sampled every 50 ms."""

    def __init__(self, pid: int) -> None:
        self.proc = psutil.Process(pid)
        self.main = 0
        self.total = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(0.05):
            try:
                main = self.proc.memory_info().rss
                children = 0
                for child in self.proc.children(recursive=True):
                    try:
                        children += child.memory_info().rss
                    except psutil.Error:
                        continue
            except psutil.Error:
                return
            self.main = max(self.main, main)
            self.total = max(self.total, main + children)

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()


@pytest.mark.slow
def test_indexing_a_2000_file_repo_stays_within_the_rss_budget(tmp_path: Path) -> None:
    budget_mb = float(os.environ.get("CODEATLAS_TEST_RSS_BUDGET_MB", "1536"))
    total_budget_mb = float(os.environ.get("CODEATLAS_TEST_RSS_TOTAL_BUDGET_MB", "2048"))
    root = tmp_path / "repo"
    assert generate_repo(root) == 2000
    home = tmp_path / "home"
    home.mkdir()
    MODELS.mkdir(parents=True, exist_ok=True)
    (home / "models").symlink_to(MODELS, target_is_directory=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CODEATLAS_")}
    proc = subprocess.Popen(
        [sys.executable, "-c", DRIVER, str(home), str(root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    sampler = TreeSampler(proc.pid)
    out, err = proc.communicate(timeout=1800)
    sampler.stop()
    assert proc.returncode == 0, err[-2000:]
    result = json.loads(out.strip().splitlines()[-1])
    main_mb, total_mb = sampler.main / MIB, sampler.total / MIB
    print(
        f"files={result['files']} embedded={result['embedded']} model={result['embedding_model']}"
        f" peak_rss_mb={result['peak_rss_mb']} sampled_main_mb={main_mb:.0f}"
        f" sampled_total_mb={total_mb:.0f}"
    )
    assert result["status"] == "succeeded", result["error"]
    assert result["files"] == 2000
    assert result["embedded"] > 2000  # the embed phase really ran
    assert result["peak_rss_mb"] <= budget_mb
    assert main_mb <= budget_mb
    assert total_mb <= total_budget_mb

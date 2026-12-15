"""Measure resident memory per indexing phase (diagnostics, not a benchmark runner).

Imports one repository into a CodeAtlas home and runs a full index in this process, as
the server's job thread does. A psutil sampler records, per phase, the peak RSS of this
process and of its parse worker processes. Prints one JSON document.

    uv run python scripts/measure_index_rss.py --home /tmp/ca-home --url https://github.com/pallets/flask
    uv run python scripts/measure_index_rss.py --home /tmp/ca-home --path ~/src/some-repo

``--models`` points at a directory of already downloaded embedding models, so repeated
measurements do not download them again (it is symlinked to ``<home>/models``).
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import threading
import time
from pathlib import Path
from typing import Any

import psutil

from codeatlas.config import AppConfig
from codeatlas.indexing.jobs import register_repo, repo_stats, run_job
from codeatlas.store import app_store
from codeatlas.store.index_store import open_index

MIB = 1024 * 1024


class Sampler:
    """Samples RSS every ``interval`` seconds and keeps the peak per phase."""

    def __init__(self, interval: float = 0.05) -> None:
        self.proc = psutil.Process()
        self.interval = interval
        self.phase = "setup"
        self.started: dict[str, float] = {"setup": time.perf_counter()}
        self.peaks: dict[str, dict[str, float]] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def set_phase(self, phase: str, done: int = 0, total: int = 0) -> None:
        if phase != self.phase:
            self.sample()
            # Written as each phase ends, so the numbers survive an out-of-memory kill.
            print(f"{self.phase}: {self.peaks.get(self.phase)}", file=sys.stderr, flush=True)
            self.phase = phase
            self.started.setdefault(phase, time.perf_counter())
            self.sample()

    def sample(self) -> None:
        main = self.proc.memory_info().rss
        children = 0
        for child in self.proc.children(recursive=True):
            try:
                children += child.memory_info().rss
            except psutil.Error:
                continue
        peak = self.peaks.setdefault(self.phase, {"main_mb": 0.0, "workers_mb": 0.0})
        peak["main_mb"] = max(peak["main_mb"], main / MIB)
        peak["workers_mb"] = max(peak["workers_mb"], children / MIB)
        peak["total_mb"] = max(peak.get("total_mb", 0.0), (main + children) / MIB)

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            self.sample()

    def __enter__(self) -> Sampler:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join()
        self.sample()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--url")
    source.add_argument("--path")
    parser.add_argument("--models", type=Path, help="existing embedding model cache to reuse")
    args = parser.parse_args()

    args.home.mkdir(parents=True, exist_ok=True)
    if args.models is not None and not (args.home / "models").exists():
        (args.home / "models").symlink_to(args.models.resolve(), target_is_directory=True)
    config = AppConfig(home=args.home)
    conn = app_store.open_app(config.app_db)
    try:
        repo = register_repo(conn, config, url=args.url, path=args.path)
        run = app_store.create_run(conn, repo.id, "full")
    finally:
        conn.close()

    started = time.perf_counter()
    with Sampler() as sampler:
        report = run_job(config, run.id, echo=sampler.set_phase)
    elapsed = time.perf_counter() - started

    conn = app_store.open_app(config.app_db)
    try:
        finished = app_store.get_run(conn, run.id)
    finally:
        conn.close()
    index = open_index(config.index_db(repo.id), read_only=True)
    try:
        stats = repo_stats(index)
    finally:
        index.close()
    result: dict[str, Any] = {
        "source": args.url or args.path,
        "status": finished.status if finished else None,
        "error": finished.error if finished else None,
        "seconds": round(elapsed, 2),
        "phase_timings_ms": report.timings_ms if report else None,
        "files": stats["files"],
        "symbols": stats["symbols"],
        "edges": stats["edges"],
        "edges_unresolved": stats["edges_unresolved"],
        "chunks": stats["chunks"],
        "embedded_chunks": stats["embedded_chunks"],
        "file_errors": len(report.errors) if report else None,
        "peak_rss_mb_by_phase": {
            phase: {k: round(v, 1) for k, v in peak.items()}
            for phase, peak in sampler.peaks.items()
        },
        "peak_rss_mb_main": round(max(p["main_mb"] for p in sampler.peaks.values()), 1),
        "peak_rss_mb_total": round(max(p["total_mb"] for p in sampler.peaks.values()), 1),
        "environment": {
            "cpus": psutil.cpu_count(),
            "ram_gb": round(psutil.virtual_memory().total / 1024**3, 1),
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
    }
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0 if result["status"] == "succeeded" else 1


if __name__ == "__main__":
    raise SystemExit(main())

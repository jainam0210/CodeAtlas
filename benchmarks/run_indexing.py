"""Benchmark full and incremental indexing on three pinned source snapshots."""

import argparse
import shutil
import sqlite3
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path
from statistics import median

from evals.common import (
    RETRIEVAL,
    RunnerError,
    entrypoint,
    environment,
    read_json,
    runtime,
    serve,
    snapshot,
    stat,
    write_reports,
)

RUNS = 3
EDIT_COUNTS = (1, 10, 100)
SAMPLE_PERIOD = 0.01
MEASURED = (
    "wall_ms",
    "job_ms",
    "sampled_peak_rss_bytes",
    "index_db_bytes",
    "index_wal_bytes",
    "files",
    "symbols",
    "edges",
)
COMMENT_PREFIXES = {".py": b"#", ".yml": b"#", ".yaml": b"#", ".css": b"/*"}
COMMENT_SUFFIXES = {".css": b" */"}
MARKUP_SUFFIXES = {".md", ".html", ".xml"}


class MemorySampler:
    """Sample the total resident memory of the server and its current descendants."""

    def __init__(self, psutil, server_pid):
        self.psutil = psutil
        self.server = psutil.Process(server_pid)
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.poll, daemon=True)
        self.samples = 0
        self.peak = 0
        self.error = None

    def sample(self):
        rss = self.server.memory_info().rss
        for worker in self.server.children(recursive=True):
            try:
                rss += worker.memory_info().rss
            except self.psutil.NoSuchProcess:
                continue
        self.samples += 1
        self.peak = max(self.peak, rss)

    def poll(self):
        try:
            while not self.done.wait(SAMPLE_PERIOD):
                self.sample()
        except self.psutil.Error as exc:
            self.error = exc

    def __enter__(self):
        self.sample()
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.done.set()
        self.thread.join()
        if exc_type is None:
            if self.error is not None:
                raise RunnerError(f"Could not sample CodeAtlas RSS: {self.error}") from self.error
            self.sample()


def index_path(env, repo_id):
    return Path(env["CODEATLAS_HOME"]) / "repos" / repo_id / "index.db"


def eligible_paths(db, source):
    # Use the published SPEC §4 schema so only files tracked by a successful index are edited.
    with closing(sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)) as conn:
        rows = conn.execute(
            """
            SELECT path
            FROM files
            WHERE (parse_status IN ('ok', 'partial') OR EXISTS (
                SELECT 1 FROM chunks WHERE chunks.file_id = files.id
            ))
                AND is_generated = 0 AND is_secret_like = 0
            ORDER BY path
            """
        ).fetchall()

    paths = []
    root = source.resolve()
    for (relative,) in rows:
        path = source / relative
        if not path.resolve().is_relative_to(root) or path.is_symlink() or not path.is_file():
            raise RunnerError("Index listed an invalid benchmark source path.")
        paths.append(path)
    # Prefer Python files so a small edit batch exercises actual parse work.
    ranked = sorted(paths, key=lambda path: (path.suffix != ".py", path.relative_to(source)))
    if len(ranked) < max(EDIT_COUNTS):
        raise RunnerError(f"Only {len(ranked)} eligible benchmark files in {source.name}.")
    return ranked


def edit_bytes(path, original):
    marker = b"CodeAtlas indexing benchmark edit"
    if path.suffix in MARKUP_SUFFIXES:
        return original + b"\n<!-- " + marker + b" -->\n"
    if path.suffix in COMMENT_PREFIXES:
        return (
            original
            + b"\n"
            + COMMENT_PREFIXES[path.suffix]
            + b" "
            + marker
            + COMMENT_SUFFIXES.get(path.suffix, b"")
            + b"\n"
        )
    return original + b"\n\n"


@contextmanager
def edited(paths):
    originals = {}
    try:
        for path in paths:
            original = path.read_bytes()
            originals[path] = original
            path.write_bytes(edit_bytes(path, original))
        yield
    finally:
        for path, original in originals.items():
            path.write_bytes(original)


def metrics(api, env, repo_id, job, memory, elapsed, files_edited):
    expected = "incremental" if files_edited else "full"
    if job["kind"] != expected:
        raise RunnerError(f"Expected a {expected} job but received {job['kind']}.")
    if files_edited and (
        job["files_modified"] != len(files_edited)
        or any(job[key] for key in ("files_added", "files_deleted", "files_renamed"))
    ):
        raise RunnerError(
            f"Refresh reported {job['files_modified']} modifications for "
            f"{len(files_edited)} edits or changed other paths."
        )
    repo = api.request(f"/repos/{repo_id}")
    stats = repo["stats"]
    if not stats or repo["status"] != "ready":
        raise RunnerError("CodeAtlas did not expose ready-repository statistics.")
    db = index_path(env, repo_id)
    wal = db.with_name(f"{db.name}-wal")
    return {
        "wall_ms": elapsed,
        "job_ms": job["duration_ms"],
        "sampled_peak_rss_bytes": memory.peak,
        "rss_samples": memory.samples,
        "index_db_bytes": db.stat().st_size,
        "index_wal_bytes": wal.stat().st_size if wal.exists() else 0,
        "files": stats["files"],
        "symbols": stats["symbols"],
        "edges": stats["edges"],
        "files_skipped": stats["files_skipped"],
        "file_errors": len(job["errors"]),
        "edits": files_edited,
    }


def refresh(api, repo_id):
    return api.wait(api.request(f"/repos/{repo_id}/refresh", method="POST")["job"])


def trial(psutil, source, workdir):
    executable, env = runtime(workdir)
    results = {}
    with serve(executable, env) as (api, pid):
        with MemorySampler(psutil, pid) as memory:
            start = time.perf_counter()
            repo_id, job = api.import_path(source)
            elapsed = (time.perf_counter() - start) * 1000
        results["full"] = metrics(api, env, repo_id, job, memory, elapsed, [])
        paths = eligible_paths(index_path(env, repo_id), source)
        for count in EDIT_COUNTS:
            selected = paths[:count]
            with edited(selected):
                with MemorySampler(psutil, pid) as memory:
                    start = time.perf_counter()
                    job = refresh(api, repo_id)
                    elapsed = (time.perf_counter() - start) * 1000
                case = metrics(
                    api,
                    env,
                    repo_id,
                    job,
                    memory,
                    elapsed,
                    [p.relative_to(source).as_posix() for p in selected],
                )
                results[f"edit_{count}"] = case
            if count != EDIT_COUNTS[-1]:
                restored = refresh(api, repo_id)
                if restored["kind"] != "incremental" or restored["files_modified"] != count:
                    raise RunnerError(
                        "The refresh restoring the baseline did not index every edit."
                    )
    return results


def summarize(runs):
    summary = {}
    for stage in runs[0]:
        stage_metrics = {}
        for key in MEASURED:
            values = [run[stage][key] for run in runs]
            stage_metrics[key] = (
                {"min": min(values), "median": median(values), "max": max(values)}
                if None not in values
                else None
            )
        summary[stage] = stage_metrics
    return summary


def display(summary):
    if summary is None:
        return "—"
    return f"{stat(summary['median'])} [{stat(summary['min'])}, {stat(summary['max'])}]"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        import psutil
    except ImportError as exc:
        raise RunnerError("psutil is required. Run with uv run --with psutil.") from exc

    pins = read_json(RETRIEVAL / "repos.lock.json")["indexing"]
    results = {}
    with tempfile.TemporaryDirectory(prefix="codeatlas-indexing-") as tmp:
        root = Path(tmp)
        executable, env = runtime(root)
        # Check that the server starts before downloading the workloads.
        with serve(executable, env):
            metadata = environment(executable, env)
        for size, pin in pins.items():
            baseline = snapshot(pin, root)
            runs = []
            for iteration in range(RUNS):
                with tempfile.TemporaryDirectory(prefix=f"{size}-{iteration + 1}-", dir=root) as d:
                    workdir = Path(d)
                    source = shutil.copytree(baseline, workdir / baseline.name)
                    runs.append(trial(psutil, source, workdir))
            results[size] = {"pin": pin, "runs": runs, "summary": summarize(runs)}

    lines = [
        "# Indexing benchmark",
        "",
        "Each cell shows the median [min, max] across three runs. Wall time includes the "
        "request and job-status polling. RSS sums the sampled server and worker RSS.",
        "",
        "| Workload | Case | Wall ms | Job ms | Peak RSS bytes | DB bytes | WAL bytes "
        "| Files | Symbols | Edges |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for size, result in results.items():
        for stage, summary in result["summary"].items():
            values = " | ".join(display(summary[key]) for key in MEASURED)
            lines.append(f"| {size} | {stage} | {values} |")
    write_reports(
        "indexing",
        {
            "environment": {**metadata, "psutil": psutil.__version__},
            "rss_sample_interval_ms": SAMPLE_PERIOD * 1000,
            "runs_per_workload": RUNS,
            "workloads": results,
        },
        lines,
    )


if __name__ == "__main__":
    entrypoint(main)

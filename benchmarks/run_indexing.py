"""Benchmark full and incremental indexing on pinned source snapshots (SPEC §18.3).

Two series per repository. The structural series runs with embeddings off: discover, parse,
resolve, analyze and chunk, after which the repository is usable. The embedding series repeats
the same jobs with the local model and reports the embed phase on its own.
"""

import argparse
import shutil
import sqlite3
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path
from statistics import median

import psutil

from evals.common import (
    EMBEDDING_MODEL,
    RESULTS,
    RETRIEVAL,
    RunnerError,
    command,
    entrypoint,
    environment,
    file_inputs,
    model_revision,
    read_json,
    runtime,
    serve,
    snapshot,
    write_reports,
)

SIZES = ("small", "medium", "large")
RUNS = 3
#: One embedding run of the large repository takes hours, so it is not repeated by default.
EMBED_RUNS = {"small": 3, "medium": 3, "large": 1}
EDIT_COUNTS = (1, 10, 100)
SAMPLE_PERIOD = 0.05
JOB_TIMEOUT = 6 * 3600
MIB = 1024 * 1024
#: Key, column title, divisor and decimals of every reported measurement.
STRUCTURAL = (
    ("job_ms", "Job s", 1000, 2),
    ("wall_ms", "Wall s", 1000, 2),
    ("peak_rss_bytes", "Peak RSS MiB", MIB, 0),
    ("index_db_bytes", "DB MiB", MIB, 1),
    ("index_wal_bytes", "WAL MiB", MIB, 1),
    ("files", "Files", 1, 0),
    ("symbols", "Symbols", 1, 0),
    ("edges", "Edges", 1, 0),
    ("chunks", "Chunks", 1, 0),
)
EMBEDDING = (
    ("embed_ms", "Embed phase s", 1000, 2),
    ("chunks_embedded", "Chunks embedded", 1, 0),
    ("before_embed_ms", "Before embed s", 1000, 2),
    ("job_ms", "Job s", 1000, 2),
    ("peak_rss_bytes", "Peak RSS MiB", MIB, 0),
    ("index_db_bytes", "DB MiB", MIB, 1),
)
COMMENT_PREFIXES = {".py": b"#", ".yml": b"#", ".yaml": b"#", ".css": b"/*"}
COMMENT_SUFFIXES = {".css": b" */"}
MARKUP_SUFFIXES = {".md", ".html", ".xml"}


class MemorySampler:
    """Sample the total resident memory of the server and its current descendants."""

    def __init__(self, server_pid):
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
            except psutil.NoSuchProcess:
                continue
        self.samples += 1
        self.peak = max(self.peak, rss)

    def poll(self):
        try:
            while not self.done.wait(SAMPLE_PERIOD):
                self.sample()
        except psutil.Error as exc:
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


class PhaseClock:
    """When each phase was first seen while polling a job, in ms since the request."""

    def __init__(self):
        self.start = time.perf_counter()
        self.seen = {}
        self.to_embed = 0

    def elapsed(self):
        return (time.perf_counter() - self.start) * 1000

    def __call__(self, job):
        if job["phase"]:
            self.seen.setdefault(job["phase"], self.elapsed())
        if job["phase"] == "embed" and job["status"] == "running":
            self.to_embed = max(self.to_embed, job["progress"]["total"] or 0)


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
    if len(paths) < max(EDIT_COUNTS):
        raise RunnerError(f"Only {len(paths)} eligible benchmark files in {source.name}.")
    return paths


def select_edits(paths, count):
    """``count`` files spread evenly over the sorted paths, Python first.

    Python is preferred because its edits are parsed and resolved. Taking the first paths
    instead would edit one directory, in django almost only small locale files.
    """
    python = [path for path in paths if path.suffix == ".py"]
    pool = python if len(python) >= count else python + [p for p in paths if p.suffix != ".py"]
    if len(python) < count:
        return pool[:count]
    return [pool[index * len(pool) // count] for index in range(count)]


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


def metrics(api, env, repo_id, job, memory, clock, elapsed, files_edited, *, embeddings):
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
    embed_start = clock.seen.get("embed") if embeddings else None
    return {
        "wall_ms": elapsed,
        "job_ms": job["duration_ms"],
        "peak_rss_bytes": memory.peak,
        "rss_samples": memory.samples,
        "codeatlas_peak_tree_rss_mb": repo["last_run"]["peak_process_tree_rss_mb"],
        "index_db_bytes": db.stat().st_size,
        "index_wal_bytes": wal.stat().st_size if wal.exists() else 0,
        "files": stats["files"],
        "symbols": stats["symbols"],
        "edges": stats["edges"],
        "chunks": stats["chunks"],
        "files_skipped": stats["files_skipped"],
        "file_errors": sum(bool(error["path"]) for error in job["errors"]),
        "phases_first_seen_ms": clock.seen,
        "before_embed_ms": embed_start,
        "embed_ms": None if embed_start is None else elapsed - embed_start,
        "chunks_embedded": clock.to_embed,
        "edits": files_edited,
    }


def refresh(api, repo_id, observe=None):
    job = api.request(f"/repos/{repo_id}/refresh", method="POST")["job"]
    return api.wait(job, timeout=JOB_TIMEOUT, observe=observe)


def trial(source, workdir, *, embeddings):
    executable, env = runtime(workdir, embeddings=embeddings)
    results = {}
    with serve(executable, env) as (api, pid):
        with MemorySampler(pid) as memory:
            clock = PhaseClock()
            repo_id, job = api.import_path(source, timeout=JOB_TIMEOUT, observe=clock)
            elapsed = clock.elapsed()
        if embeddings:
            api.require_embeddings(repo_id, job)
        results["full"] = metrics(
            api, env, repo_id, job, memory, clock, elapsed, [], embeddings=embeddings
        )
        paths = eligible_paths(index_path(env, repo_id), source)
        for count in EDIT_COUNTS:
            selected = select_edits(paths, count)
            with edited(selected):
                with MemorySampler(pid) as memory:
                    clock = PhaseClock()
                    job = refresh(api, repo_id, clock)
                    elapsed = clock.elapsed()
                if embeddings:
                    api.require_embeddings(repo_id, job)
                results[f"edit_{count}"] = metrics(
                    api,
                    env,
                    repo_id,
                    job,
                    memory,
                    clock,
                    elapsed,
                    [p.relative_to(source).as_posix() for p in selected],
                    embeddings=embeddings,
                )
            if count != EDIT_COUNTS[-1]:
                restored = refresh(api, repo_id)
                if restored["kind"] != "incremental" or restored["files_modified"] != count:
                    raise RunnerError(
                        "The refresh restoring the baseline did not index every edit."
                    )
    return results


def summarize(runs, keys):
    """Median, minimum and maximum of each measurement over the runs, by stage."""
    result = {}
    for stage in runs[0]:
        result[stage] = {}
        for key in keys:
            values = [run[stage][key] for run in runs]
            result[stage][key] = (
                {"min": min(values), "median": median(values), "max": max(values)}
                if None not in values
                else None
            )
    return result


def display(values, divisor, decimals):
    if values is None:
        return "—"
    low, middle, high = (
        f"{values[key] / divisor:,.{decimals}f}" for key in ("min", "median", "max")
    )
    return middle if low == high else f"{middle} [{low}, {high}]"


def table(title, series, columns):
    lines = [
        "",
        f"## {title} (N={len(series['runs'])})",
        "",
        "| Case | " + " | ".join(name for _, name, _, _ in columns) + " |",
        "| --- |" + " ---: |" * len(columns),
    ]
    for stage, values in series["summary"].items():
        row = " | ".join(display(values[key], div, dec) for key, _, div, dec in columns)
        lines.append(f"| {stage} | {row} |")
    return lines


def series(baseline, root, runs, *, embeddings):
    columns = EMBEDDING if embeddings else STRUCTURAL
    results = []
    for iteration in range(runs):
        with tempfile.TemporaryDirectory(prefix=f"run-{iteration + 1}-", dir=root) as directory:
            workdir = Path(directory)
            source = shutil.copytree(baseline, workdir / baseline.name)
            results.append(trial(source, workdir, embeddings=embeddings))
        full = results[-1]["full"]
        kind = "embedding" if embeddings else "structural"
        print(f"{kind} run {iteration + 1}/{runs}: full index {full['job_ms']} ms", flush=True)
    return {"runs": results, "summary": summarize(results, [key for key, _, _, _ in columns])}


def benchmark(size, runs, embed_runs, out):
    lock = RETRIEVAL / "repos.lock.json"
    pin = read_json(lock)["indexing"][size]
    with tempfile.TemporaryDirectory(prefix="codeatlas-indexing-") as tmp:
        root = Path(tmp)
        executable, env = runtime(root)
        metadata = environment(executable, env)
        baseline = snapshot(pin, root)
        structural = series(baseline, root, runs, embeddings=False)
        embedding = series(baseline, root, embed_runs, embeddings=True) if embed_runs else None

    lines = [
        f"# Indexing benchmark: {size} ({pin['repo']})",
        "",
        "Each cell is the median, with [minimum, maximum] where runs differ. Job time is measured "
        "by the server, wall time by the runner including the request and polling. RSS is the "
        "sampled sum over the server and its parse workers, so shared pages count repeatedly. "
        "The repositories are snapshots without Git history.",
        *table("Structural index, embeddings off", structural, STRUCTURAL),
    ]
    if embedding:
        lines += table("With local embeddings", embedding, EMBEDDING)
        lines += [
            "",
            "The embed phase is timed by polling every 100 ms. In the full index it includes "
            "loading the model.",
        ]
    write_reports(
        f"indexing-{size}",
        {
            "command": command(
                "benchmarks.run_indexing", size, "--runs", runs, "--embed-runs", embed_runs
            ),
            "inputs": {
                "repository": pin,
                "files": file_inputs(lock),
                "edit_counts": EDIT_COUNTS,
                "rss_sample_interval_ms": SAMPLE_PERIOD * 1000,
                "embedding_model": EMBEDDING_MODEL if embed_runs else None,
                "embedding_model_revision": model_revision(EMBEDDING_MODEL) if embed_runs else None,
            },
            "environment": metadata,
            "structural": structural,
            "embedding": embedding,
        },
        lines,
        out,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", choices=SIZES)
    parser.add_argument("--runs", type=int, default=RUNS, help="structural runs")
    parser.add_argument(
        "--embed-runs",
        type=int,
        help="runs with embeddings (default: 3, and 1 for large); 0 leaves them out",
    )
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    embed_runs = EMBED_RUNS[args.size] if args.embed_runs is None else args.embed_runs
    if args.runs < 1 or embed_runs < 0:
        parser.error("--runs must be at least 1 and --embed-runs at least 0")
    benchmark(args.size, args.runs, embed_runs, args.out)


if __name__ == "__main__":
    entrypoint(main)

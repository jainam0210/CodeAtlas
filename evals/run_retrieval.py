"""Measure HTTP retrieval against commit-pinned, manually labelled questions."""

import argparse
import math
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from statistics import mean

from evals.common import (
    RESULTS,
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

MODES = ("keyword", "semantic", "hybrid", "hybrid_graph")
KS = (5, 10)
PAGE_SIZE = 20


def matches(result, evidence):
    if result["path"] != evidence["path"]:
        return False
    if result["symbol"] and result["symbol"]["qualified_name"] == evidence["symbol"]:
        return True
    start, end = result["start_line"], result["end_line"]
    return start is not None and end is not None and start <= evidence["line"] <= end


def mark(rank, result, evidence, found_files, found_symbols):
    path = result["path"]
    if path in evidence and path not in found_files:
        found_files[path] = rank
    relevant = evidence.get(path, ())
    name = result["symbol"]["qualified_name"] if result["symbol"] else None
    if any(item["symbol"] == name for item in relevant):
        found_symbols.setdefault((path, name), rank)
        return
    item = next((item for item in relevant if matches(result, item)), None)
    if item:
        found_symbols.setdefault((path, item["symbol"]), rank)


def rank_metrics(hit_ranks, relevant_count):
    first_rank = min(hit_ranks, default=None)
    result = {"mrr": 1 / first_rank if first_rank else 0.0}
    for k in KS:
        hits = sum(rank <= k for rank in hit_ranks)
        result[f"recall@{k}"] = hits / relevant_count
        result[f"precision@{k}"] = hits / k
    return result


def evaluate_query(api, repo_id, mode, record):
    evidence = {}
    for item in record["relevant"]:
        evidence.setdefault(item["path"], []).append(item)
    files, symbols = {}, {}
    rank = 0
    page = 1
    top = []
    total = None
    latency_ms = None
    service_ms = None
    while True:
        start = time.perf_counter()
        result = api.request(
            f"/repos/{repo_id}/search",
            params={"q": record["question"], "mode": mode, "page": page, "page_size": PAGE_SIZE},
        )
        elapsed_ms = (time.perf_counter() - start) * 1000
        if result["mode"] != mode or result["query"] != record["question"]:
            raise RunnerError(f"Search response for {record['id']} did not identify the request.")
        if mode != "keyword" and not result["semantic_available"]:
            raise RunnerError(
                f"Semantic retrieval is unavailable for {record['id']} in {mode} mode."
            )
        if page == 1:
            latency_ms = elapsed_ms
            service_ms = result["took_ms"]
            total = result["total"]
        if result["page"] != page or result["total"] != total:
            raise RunnerError(f"Search pagination changed while scoring {record['id']}.")
        for row in result["items"]:
            rank += 1
            mark(rank, row, evidence, files, symbols)
            if rank <= max(KS):
                top.append(
                    {
                        "rank": rank,
                        "path": row["path"],
                        "start_line": row["start_line"],
                        "end_line": row["end_line"],
                        "symbol": row["symbol"]["qualified_name"] if row["symbol"] else None,
                    }
                )
        if rank >= total or (rank >= max(KS) and files and symbols):
            break
        if not result["items"]:
            raise RunnerError(f"Search returned an empty page before reaching {total} results.")
        page += 1

    return {
        "id": record["id"],
        "repo": record["repo"],
        "http_latency_ms": latency_ms,
        "server_took_ms": service_ms,
        "total_results": total,
        "results_examined": rank,
        "top_results": top,
        "file_hits": [{"path": path, "rank": hit} for path, hit in files.items()],
        "symbol_hits": [
            {"path": path, "symbol": name, "rank": hit} for (path, name), hit in symbols.items()
        ],
        "metrics": {
            "file": rank_metrics(list(files.values()), len(evidence)),
            "symbol": rank_metrics(list(symbols.values()), len(record["relevant"])),
        },
    }


def percentile(values, fraction):
    """Nearest-rank percentile of observed query latencies."""
    ordered = sorted(values)
    return ordered[math.ceil(fraction * len(ordered)) - 1]


def aggregate(queries):
    result = {
        kind: {
            key: mean(q["metrics"][kind][key] for q in queries)
            for key in queries[0]["metrics"][kind]
        }
        for kind in ("file", "symbol")
    }
    times = [q["http_latency_ms"] for q in queries]
    result["latency_ms"] = {"p50": percentile(times, 0.5), "p95": percentile(times, 0.95)}
    return result


@contextmanager
def protect_holdout(split):
    if split == "dev":
        yield
        return
    RESULTS.mkdir(parents=True, exist_ok=True)
    lock = RESULTS / ".retrieval-test.lock"
    try:
        handle = lock.open("x", encoding="utf-8")
    except FileExistsError:
        raise RunnerError("The held-out retrieval evaluation already has an active run.") from None
    try:
        with handle:
            if any((RESULTS / f"retrieval-test.{ext}").exists() for ext in ("json", "md")):
                raise RunnerError("A held-out retrieval report already exists.")
            yield
    finally:
        lock.unlink()


def run(split):
    pins = read_json(RETRIEVAL / "repos.lock.json")["retrieval"]
    questions = read_json(RETRIEVAL / f"{split}.json")
    raw = {mode: [] for mode in MODES}
    with tempfile.TemporaryDirectory(prefix="codeatlas-retrieval-") as tmp:
        workdir = Path(tmp)
        executable, env = runtime(workdir)
        with serve(executable, env) as (api, _):
            for key, pin in pins.items():
                repo_id, _ = api.import_path(snapshot(pin, workdir))
                for index, question in enumerate(q for q in questions if q["repo"] == key):
                    # Rotate modes so the same one does not always run first for each question.
                    ordered_modes = MODES[index % len(MODES) :] + MODES[: index % len(MODES)]
                    for mode in ordered_modes:
                        raw[mode].append(evaluate_query(api, repo_id, mode, question))
        metadata = environment(executable, env)

    results = {mode: {"queries": rows, "metrics": aggregate(rows)} for mode, rows in raw.items()}
    lines = [
        f"# Retrieval evaluation ({split})",
        "",
        "Macro-average across questions. Duplicate hits consume a result rank. "
        "Latency covers the first HTTP page for each query.",
        "",
        "| Mode | Relevance | Recall@5 | Recall@10 | Precision@5 | MRR | p50 ms | p95 ms |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode, result in results.items():
        for kind in ("file", "symbol"):
            metrics = result["metrics"][kind]
            latency = result["metrics"]["latency_ms"]
            lines.append(
                f"| {mode} | {kind} | {stat(metrics['recall@5'])} | {stat(metrics['recall@10'])} "
                f"| {stat(metrics['precision@5'])} | {stat(metrics['mrr'])} "
                f"| {stat(latency['p50'])} | {stat(latency['p95'])} |"
            )
    write_reports(
        f"retrieval-{split}",
        {"environment": metadata, "split": split, "pins": pins, "modes": results},
        lines,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    args = parser.parse_args()
    with protect_holdout(args.split):
        run(args.split)


if __name__ == "__main__":
    entrypoint(main)

"""Measure HTTP retrieval against commit-pinned, manually labelled questions."""

import argparse
import math
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from statistics import mean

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
    stat,
    write_reports,
)

#: The signals each mode combines when nothing has failed. From simple to complex.
MODE_SIGNALS = {
    "keyword": {"keyword"},
    "semantic": {"semantic"},
    "hybrid": {"keyword", "symbol", "semantic"},
    "hybrid_graph": {"keyword", "symbol", "semantic", "graph"},
}
MODES = tuple(MODE_SIGNALS)
#: Modes whose selection scores differ by less than this are tied, and the simplest wins.
TIE = 0.005
WARM_UP = "warm up the model, the vectors and the graph"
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


def check_page(result, mode, question):
    """Reject a page that did not come from the full requested mode.

    If the query cannot be embedded, hybrid search answers from the other signals and
    semantic search answers nothing. Both look like normal results, so scoring them would
    measure something else than the mode they are reported under.
    """
    if result["mode"] != mode or result["query"] != question:
        raise RunnerError(f"The search response does not identify the request {question!r}.")
    signals = result.get("effective_signals")
    if signals is None or set(signals) != MODE_SIGNALS[mode]:
        raise RunnerError(
            f"Degraded {mode} search for {question!r}: it used {signals}, not "
            f"{sorted(MODE_SIGNALS[mode])}. {result.get('notice') or ''}"
        )
    expected = EMBEDDING_MODEL if "semantic" in signals else None
    if result.get("embedding_model") != expected:
        raise RunnerError(
            f"{mode} search for {question!r} used the embedding model "
            f"{result.get('embedding_model')}, not {expected}."
        )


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
    effective = {}
    while True:
        start = time.perf_counter()
        result = api.request(
            f"/repos/{repo_id}/search",
            params={"q": record["question"], "mode": mode, "page": page, "page_size": PAGE_SIZE},
        )
        elapsed_ms = (time.perf_counter() - start) * 1000
        check_page(result, mode, record["question"])
        if page == 1:
            effective = {
                "effective_signals": result["effective_signals"],
                "embedding_model": result["embedding_model"],
                "notice": result["notice"],
            }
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
        **effective,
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


def selection_score(metrics):
    """Mean of MRR and Recall@10 over file and symbol relevance. Fixed before the first run."""
    return mean(metrics[kind][key] for kind in ("file", "symbol") for key in ("mrr", "recall@10"))


def select_mode(scores):
    best = max(scores.values())
    return next(mode for mode in MODES if mode in scores and scores[mode] > best - TIE)


def by_repository(rows):
    return {repo: aggregate([q for q in rows if q["repo"] == repo]) for repo in
            dict.fromkeys(q["repo"] for q in rows)}  # fmt: skip


def development_winner(out):
    report = out / "retrieval-dev.json"
    if not report.is_file():
        raise RunnerError("Run the dev split first: the held-out run uses only its best mode.")
    return read_json(report)["selection"]["mode"], report


@contextmanager
def protect_holdout(split, out):
    if split == "dev":
        yield
        return
    out.mkdir(parents=True, exist_ok=True)
    lock = out / ".retrieval-test.lock"
    try:
        handle = lock.open("x", encoding="utf-8")
    except FileExistsError:
        raise RunnerError("The held-out retrieval evaluation already has an active run.") from None
    try:
        with handle:
            # Another results directory does not allow a second look at the held-out split.
            if any(
                (directory / f"retrieval-test.{ext}").exists()
                for directory in {out, RESULTS}
                for ext in ("json", "md")
            ):
                raise RunnerError("A held-out retrieval report already exists.")
            yield
    finally:
        lock.unlink()


def measure(api, repo_id, modes, questions):
    """Score the questions of one repository. Returns results by mode and warm-up times."""
    warm_up = {}
    for mode in modes:
        start = time.perf_counter()
        params = {"q": WARM_UP, "mode": mode, "page": 1, "page_size": PAGE_SIZE}
        check_page(api.request(f"/repos/{repo_id}/search", params=params), mode, WARM_UP)
        warm_up[mode] = (time.perf_counter() - start) * 1000
    results = {mode: [] for mode in modes}
    for index, question in enumerate(questions):
        # Rotate modes so the same one does not always run first for each question.
        shift = index % len(modes)
        for mode in modes[shift:] + modes[:shift]:
            results[mode].append(evaluate_query(api, repo_id, mode, question))
    return results, warm_up


def summary(split, results, selection):
    lines = [
        f"# Retrieval evaluation ({split})",
        "",
        "Macro-average across questions. Duplicate hits consume a result rank. "
        "Latency covers the first HTTP page for each query, after one unscored query per mode "
        "and repository.",
        "",
        "| Mode | Relevance | Recall@5 | Recall@10 | Precision@5 | MRR | p50 ms | p95 ms |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    def row(name, kind, metrics):
        latency = metrics["latency_ms"]
        scores = metrics[kind]
        return (
            f"| {name} | {kind} | {stat(scores['recall@5'])} | {stat(scores['recall@10'])} "
            f"| {stat(scores['precision@5'])} | {stat(scores['mrr'])} "
            f"| {latency['p50']:.1f} | {latency['p95']:.1f} |"
        )

    for mode, result in results.items():
        lines += [row(mode, kind, result["metrics"]) for kind in ("file", "symbol")]
    lines += [
        "",
        "## By repository",
        "",
        "| Repository, mode | Relevance | Recall@5 | Recall@10 | Precision@5 | MRR | p50 ms "
        "| p95 ms |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for repo in next(iter(results.values()))["by_repository"]:
        for mode, result in results.items():
            metrics = result["by_repository"][repo]
            lines += [row(f"{repo}, {mode}", kind, metrics) for kind in ("file", "symbol")]
    for mode, result in results.items():
        missed = [q["id"] for q in result["queries"] if not q["metrics"]["file"]["recall@10"]]
        lines += ["", f"No relevant file in the top 10 ({mode}): {', '.join(missed) or 'none'}."]
    if split == "dev":
        scores = ", ".join(f"{mode} {score:.3f}" for mode, score in selection["scores"].items())
        lines += [
            "",
            "## Selection",
            "",
            f"Best mode: **{selection['mode']}**. Selection score (mean of MRR and Recall@10 over "
            f"file and symbol relevance): {scores}. Differences under {TIE} are ties, and the "
            "simpler mode wins.",
        ]
    return lines


def run(split, out):
    pins = read_json(RETRIEVAL / "repos.lock.json")["retrieval"]
    questions = read_json(RETRIEVAL / f"{split}.json")
    inputs = {
        "repositories": pins,
        "files": file_inputs(RETRIEVAL / "repos.lock.json", RETRIEVAL / f"{split}.json"),
        "questions": len(questions),
    }
    modes = MODES
    selection = None
    if split == "test":
        mode, report = development_winner(out)
        modes = (mode,)
        selection = {"mode": mode, "chosen_by": report.name}
    raw = {mode: [] for mode in modes}
    indexes = {}
    with tempfile.TemporaryDirectory(prefix="codeatlas-retrieval-") as tmp:
        workdir = Path(tmp)
        executable, env = runtime(workdir, embeddings=True)
        metadata = environment(executable, env)
        with serve(executable, env) as (api, _):
            for key, pin in pins.items():
                repo_id, job = api.import_path(snapshot(pin, workdir), timeout=7200)
                chunks = api.require_embeddings(repo_id, job)
                results, warm_up = measure(
                    api, repo_id, modes, [q for q in questions if q["repo"] == key]
                )
                for mode, rows in results.items():
                    raw[mode] += rows
                indexes[key] = {
                    "embedded_chunks": chunks,
                    "index_job_ms": job["duration_ms"],
                    "warm_up_ms": warm_up,
                }
                print(f"{key}: {chunks} chunks, {len(next(iter(results.values())))} questions")
    inputs["embedding_model"] = EMBEDDING_MODEL
    inputs["embedding_model_revision"] = model_revision(EMBEDDING_MODEL)

    results = {
        mode: {"metrics": aggregate(rows), "by_repository": by_repository(rows), "queries": rows}
        for mode, rows in raw.items()
    }
    if split == "dev":
        scores = {mode: selection_score(result["metrics"]) for mode, result in results.items()}
        selection = {"mode": select_mode(scores), "scores": scores, "tie": TIE}
    write_reports(
        f"retrieval-{split}",
        {
            "command": command("evals.run_retrieval", "--split", split),
            "inputs": inputs,
            "environment": metadata,
            "split": split,
            "selection": selection,
            "indexes": indexes,
            "modes": results,
        },
        summary(split, results, selection),
        out,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split",
        choices=("dev", "test"),
        default="dev",
        help="test is held out: one run, only with the best mode of the dev report",
    )
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    with protect_holdout(args.split, args.out):
        run(args.split, args.out)


if __name__ == "__main__":
    entrypoint(main)

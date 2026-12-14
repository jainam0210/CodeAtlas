"""Dataset and runner checks that never import or execute fixture source."""

# ruff: noqa: S101

import io
import tarfile
from collections import Counter, deque
from pathlib import Path, PurePosixPath

import pytest

from benchmarks.run_indexing import edited, summarize
from evals import run_retrieval
from evals.common import (
    FIXTURES,
    RETRIEVAL,
    RunnerError,
    extract_snapshot,
    fixture_labels,
    read_json,
)
from evals.run_impact import path_diagnostics, score_impact
from evals.run_retrieval import evaluate_query, mark, percentile
from evals.run_static import score

LANGUAGES = {"c", "cpp", "go", "java", "javascript", "kotlin", "python", "rust", "typescript"}


def test_fixture_ground_truth_is_consistent():
    labels = fixture_labels()
    assert {label["language"] for label in labels} == LANGUAGES
    for label in labels:
        root = FIXTURES / label["language"]
        files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
        symbols = {s["qualified_name"]: s["file"] for s in label["symbols"]}
        assert len(symbols) == len(label["symbols"])
        for symbol in label["symbols"]:
            assert (root / symbol["file"]).read_text().splitlines()[symbol["line"] - 1].strip()
        unresolved = [e for e in label["calls"] if e["confidence"] == "unresolved"]
        assert len(unresolved) == 1
        assert unresolved[0]["dst"] not in symbols
        for e in label["imports"]:
            assert {e["src"], e["dst"]} <= files
        for kind in ("calls", "inherits"):
            for e in label[kind]:
                assert e["src"] in symbols
                if e["confidence"] != "unresolved":
                    assert e["dst"] in symbols
        assert len(label["impact"]) == 5
        assert len({case["target"] for case in label["impact"]}) == 5
        for case in label["impact"]:
            assert_impact_paths(label, symbols, case)


def assert_impact_paths(label, symbols, case):
    # The graph invariant checks the hand-labelled sets; it does not generate or replace them.
    reverse = {}
    for relation in ("imports", "calls", "inherits"):
        kind = "file" if relation == "imports" else "symbol"
        for e in label[relation]:
            if e["confidence"] != "unresolved":
                reverse.setdefault(f"{kind}:{e['dst']}", set()).add(f"{kind}:{e['src']}")
    target = case["target"]
    inbound = set(reverse.get(target, set()))
    if target.startswith("symbol:"):
        file = symbols[target.removeprefix("symbol:")]
        inbound.update(reverse.get(f"file:{file}", set()))
    visited = {target: 0}
    pending = deque((dep, 1) for dep in inbound)
    saw_cycle = False
    while pending:
        member, depth = pending.popleft()
        saw_cycle |= member == target
        if member in visited or depth > 5:
            continue
        visited[member] = depth
        pending.extend((dep, depth + 1) for dep in reverse.get(member, set()))
    assert set(case["direct"]) == {p for p, depth in visited.items() if depth == 1}, target
    assert set(case["transitive"]) == {p for p, depth in visited.items() if depth > 1}, target
    assert case["cycle"] == saw_cycle, target


def test_retrieval_splits_and_pins():
    pins = read_json(RETRIEVAL / "repos.lock.json")
    dev = read_json(RETRIEVAL / "dev.json")
    held_out = read_json(RETRIEVAL / "test.json")
    assert Counter(q["repo"] for q in dev) == dict.fromkeys(pins["retrieval"], 10)
    assert Counter(q["repo"] for q in held_out) == dict.fromkeys(pins["retrieval"], 5)
    questions = dev + held_out
    assert len({q["id"] for q in questions}) == 60
    assert len({q["question"] for q in questions}) == 60
    for q in questions:
        relevant = q["relevant"]
        assert relevant
        assert len({(item["path"], item["symbol"]) for item in relevant}) == len(relevant)
        for item in relevant:
            path = PurePosixPath(item["path"])
            assert not path.is_absolute()
            assert ".." not in path.parts
            assert item["line"] > 0
    for group in pins.values():
        for pin in group.values():
            assert len(bytes.fromhex(pin["commit"])) == 20


def test_static_confidence_mismatch_counts_as_extra_and_missing():
    label = {
        "symbols": [
            {"file": "test.py", "qualified_name": "test.fn", "kind": "function", "line": 1}
        ],
        "calls": [{"src": "test.fn", "dst": "cb[k]", "confidence": "unresolved"}],
    }
    payload = {
        "symbols": [
            {"path": "test.py", "qualified_name": "test.fn", "kind": "function", "start_line": 1}
        ],
        "edges": [{"type": "calls", "src": "test.fn", "dst": "cb[k]", "confidence": "inferred"}],
    }
    report = score(label, payload)
    assert report["declarations"]["f1"] == 1
    assert report["calls"]["fp"] == report["calls"]["fn"] == 1
    assert report["calls"]["unresolved_rate"] == 0
    assert report["calls"]["expected_unresolved_rate"] == 1
    assert report["imports"]["precision"] is None


def test_impact_comparison_keeps_depth_and_diagnoses_missing_paths():
    label = {
        "target": "symbol:target",
        "direct": ["symbol:caller"],
        "transitive": [],
        "cycle": False,
    }
    response = {
        "truncated": False,
        "direct": [{"id": "symbol:2", "reason": "called through an alias"}],
        "transitive": [{"id": "symbol:1", "reason": "calls an intermediary"}],
        "cycle_warning": None,
    }
    identifiers = {"symbol:1": "symbol:caller", "symbol:2": "symbol:extra"}
    result = score_impact(label, response, identifiers.__getitem__, lambda member: member)
    assert result["metrics"]["direct"]["false_positives"] == ["symbol:extra"]
    assert result["metrics"]["direct"]["false_negatives"] == ["symbol:caller"]
    assert result["discrepancy_reasons"]["direct FN symbol:caller"].startswith("The node appeared")
    assert result["cycle_actual"] is False


def test_impact_diagnostic_finds_missing_importer_edge():
    label = {
        "symbols": [{"file": "core.py", "qualified_name": "core.target"}],
        "imports": [{"src": "entry.py", "dst": "core.py", "confidence": "confirmed"}],
    }
    missing = path_diagnostics(label, {"edges": []}, "symbol:core.target")
    assert "imports entry.py → core.py" in missing("file:entry.py")
    present = path_diagnostics(
        label,
        {"edges": [{"type": "imports", **label["imports"][0]}]},
        "symbol:core.target",
    )
    assert "the impact response omitted the node" in present("file:entry.py")


def test_holdout_protects_existing_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_retrieval, "RESULTS", tmp_path)
    report = tmp_path / "retrieval-test.json"
    report.write_text('{"complete": true}', encoding="utf-8")

    def start_holdout():
        with run_retrieval.protect_holdout("test"):
            pytest.fail("An existing holdout report must block a second run")

    with pytest.raises(RunnerError, match="already exists"):
        start_holdout()
    assert report.read_text(encoding="utf-8") == '{"complete": true}'
    assert list(tmp_path.iterdir()) == [report]


def test_search_paginates_for_mrr_without_awarding_credit_twice():
    answer = {"path": "right.py", "symbol": "right.answer", "line": 2}
    query = {
        "id": "sample",
        "repo": "demo",
        "question": "Where is the answer?",
        "relevant": [answer],
    }
    junk = {"path": "wrong.py", "symbol": None, "start_line": None, "end_line": None}
    hit = {"path": "right.py", "symbol": None, "start_line": 1, "end_line": 3}

    class SearchAPI:
        def request(self, route, *, params):
            assert route == "/repos/demo/search"
            page = params["page"]
            return {
                "mode": "semantic",
                "query": query["question"],
                "semantic_available": True,
                "total": 24,
                "page": page,
                "took_ms": 1,
                "items": [junk] * 20 if page == 1 else [junk, junk, hit, hit],
            }

    result = evaluate_query(SearchAPI(), "demo", "semantic", query)
    assert result["metrics"]["file"]["recall@10"] == 0
    assert result["metrics"]["symbol"]["mrr"] == pytest.approx(1 / 23)
    assert len(result["file_hits"]) == len(result["symbol_hits"]) == 1
    assert percentile([9, 1, 7, 3], 0.5) == 3

    files, symbols = {}, {}
    mark(1, {**hit, "start_line": 5, "end_line": 6}, {"right.py": [answer]}, files, symbols)
    assert files == {"right.py": 1}
    assert symbols == {}


def test_benchmark_restores_original_even_when_refresh_fails(tmp_path):
    source = tmp_path / "original.py"
    source.write_bytes(b"x = 1\r\n")

    def fail_refresh():
        with edited([source]):
            assert source.read_bytes().startswith(b"x = 1\r\n\n# CodeAtlas")
            raise RunnerError("refresh failed")

    with pytest.raises(RunnerError, match="refresh failed"):
        fail_refresh()
    assert source.read_bytes() == b"x = 1\r\n"


def test_benchmark_keeps_min_median_max_and_unavailable_job_time():
    observations = []
    for time_ms in (5, 2, 10):
        values = dict.fromkeys(
            (
                "sampled_peak_rss_bytes",
                "index_db_bytes",
                "index_wal_bytes",
                "files",
                "symbols",
                "edges",
            ),
            1,
        )
        observations.append({"full": {**values, "wall_ms": time_ms, "job_ms": None}})
    assert summarize(observations)["full"]["wall_ms"] == {"min": 2, "median": 5, "max": 10}
    assert summarize(observations)["full"]["job_ms"] is None


def test_archive_extraction_does_not_follow_links_or_relative_names(tmp_path):
    dest = tmp_path / "destination"
    dest.mkdir()
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        directory = tarfile.TarInfo("repo-commit/dir")
        directory.type = tarfile.SYMTYPE
        directory.linkname = "../outside"
        tar.addfile(directory)
        regular = tarfile.TarInfo("repo-commit/dir/source.txt")
        regular.size = 3
        tar.addfile(regular, io.BytesIO(b"abc"))
        tar.addfile(tarfile.TarInfo("repo-commit/../escape.txt"))
    archive.seek(0)
    with pytest.raises(RunnerError, match="Invalid path"):
        extract_snapshot(archive, dest, "repo-commit")
    assert (dest / "dir" / "source.txt").read_bytes() == b"abc"
    assert not (tmp_path / "escape.txt").exists()
    assert not Path(dest / "dir").is_symlink()

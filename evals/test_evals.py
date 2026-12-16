"""Dataset and runner checks that never import or execute fixture source."""

# ruff: noqa: S101

import io
import tarfile
from collections import Counter, deque
from pathlib import Path, PurePosixPath

import numpy as np
import pytest

from benchmarks.run_indexing import PhaseClock, edited, select_edits, summarize
from evals import common, run_ai, run_retrieval
from evals.common import (
    EMBEDDING_MODEL,
    FIXTURES,
    RETRIEVAL,
    RunnerError,
    canonical_label,
    canonical_name,
    extract_snapshot,
    fixture_labels,
    read_json,
    runtime,
    write_reports,
)
from evals.run_impact import extra_cause, path_diagnostics, score_impact
from evals.run_retrieval import MODE_SIGNALS, evaluate_query, mark, percentile, select_mode
from evals.run_static import LABEL_CHANGES, original_label, score, totals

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


def test_static_confidence_mismatch_is_a_target_match_but_not_a_full_match():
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
    calls = report["edges"]["calls"]
    assert report["declarations"]["f1"] == 1
    assert (calls["target_match"]["tp"], calls["target_match"]["f1"]) == (1, 1)
    assert calls["full_match"]["fp"] == calls["full_match"]["fn"] == 1
    assert calls["confidence_disagreements"] == [
        {"src": "test.fn", "dst": "cb[k]", "expected": ["unresolved"], "actual": ["inferred"]}
    ]
    assert calls["unresolved_rate"] == 0
    assert calls["expected_unresolved_rate"] == 1
    assert report["edges"]["imports"]["target_match"]["precision"] is None
    combined = totals({"a": {"metrics": report}, "b": {"metrics": report}})["edges"]["all"]
    assert (combined["target_match"]["tp"], combined["full_match"]["fp"]) == (2, 2)


def test_static_wrong_target_fails_both_metrics():
    symbols = [{"file": "a.py", "qualified_name": "a.f", "kind": "function", "line": 1}]
    label = {"symbols": symbols, "calls": [{"src": "a.f", "dst": "a.g", "confidence": "inferred"}]}
    edge = {"type": "calls", "src": "a.f", "dst": "a.h", "confidence": "inferred"}
    calls = score(label, {"symbols": [], "edges": [edge]})["edges"]["calls"]
    for match in ("target_match", "full_match"):
        assert (calls[match]["tp"], calls[match]["fp"], calls[match]["fn"]) == (0, 1, 1)
    assert calls["confidence_disagreements"] == []


def test_separators_are_equivalent_but_file_names_are_exact():
    files = {"include/base.hpp", "main.c"}
    cpp = canonical_name("include/base.hpp::base::Base::work", files)
    assert cpp == canonical_name("include/base.hpp::base.Base.work", files)
    assert cpp == "include/base.hpp::base.Base.work"
    assert canonical_name("crate::leaf::Leaf", files) == canonical_name("crate.leaf.Leaf", files)
    # The dot of a file name is not a separator.
    assert canonical_name("main.c::f", files) != canonical_name("main::c::f", files)
    assert canonical_name("main.c::f", files) == "main.c::f"

    label = {
        "symbols": [
            {"file": "a.hpp", "qualified_name": "a.hpp::n.f", "kind": "function", "line": 1},
            {"file": "a.hpp", "qualified_name": "a.hpp::n.g", "kind": "function", "line": 2},
        ],
        "imports": [{"src": "a.hpp", "dst": "b.hpp", "confidence": "confirmed"}],
        "calls": [{"src": "a.hpp::n.f", "dst": "a.hpp::n.g", "confidence": "confirmed"}],
        "impact": [
            {"target": "symbol:a.hpp::n.g", "direct": ["symbol:a.hpp::n.f", "file:a.hpp"],
             "transitive": [], "cycle": False}
        ],
    }  # fmt: skip
    payload = {
        "symbols": [
            {"path": "a.hpp", "qualified_name": f"a.hpp::n::{name}", "kind": "function",
             "start_line": line}
            for line, name in enumerate("fg", 1)
        ],
        "edges": [
            {"type": "calls", "src": "a.hpp::n::f", "dst": "a.hpp::n::g",
             "confidence": "confirmed"},
            {"type": "imports", "src": "a.hpp", "dst": "b::hpp", "confidence": "confirmed"},
        ],
    }  # fmt: skip
    report = score(label, payload)
    assert report["declarations"]["tp"] == 2
    assert report["edges"]["calls"]["full_match"]["f1"] == 1
    assert report["edges"]["imports"]["target_match"]["tp"] == 0
    native = {**label["impact"][0], "target": "symbol:a.hpp::n::g"}
    assert canonical_label({**label, "impact": [native]})["impact"] == label["impact"]


def test_same_scope_call_labels_follow_the_general_confidence_rule():
    labels = {label["language"]: label for label in fixture_labels()}
    changes = read_json(LABEL_CHANGES)
    assert Counter(c["language"] for c in changes) == {"java": 4, "cpp": 4, "kotlin": 3, "c": 2}
    for change in changes:
        assert change["reason"]
        assert change["original"] != change["current"]
        assert labels[change["language"]][change["section"]].count(change["current"]) == 1
        assert change["current"]["confidence"] == "confirmed"
    # A call into an included file stays a heuristic.
    included = [e for e in labels["cpp"]["calls"] if e["dst"].startswith("include/rival.hpp")]
    assert [e["confidence"] for e in included] == ["inferred"]


def test_original_labels_are_restored_for_the_comparison():
    before = {"src": "a.f", "dst": "a.g", "confidence": "inferred"}
    after = {**before, "confidence": "confirmed"}
    other = {"src": "a.f", "dst": "a.h", "confidence": "inferred"}
    label = {"language": "c", "symbols": [], "calls": [after, other]}
    change = {"language": "c", "section": "calls", "original": before, "current": after}
    unrelated = {**change, "language": "go", "current": before}
    restored = original_label(label, [change, unrelated])
    assert restored["calls"] == [before, other]
    assert label["calls"] == [after, other]
    payload = {"symbols": [], "edges": [{"type": "calls", **after}, {"type": "calls", **other}]}
    old, new = (score(item, payload)["edges"]["calls"] for item in (restored, label))
    assert old["target_match"]["f1"] == new["target_match"]["f1"] == 1
    assert (old["full_match"]["f1"], new["full_match"]["f1"]) == (0.5, 1)
    with pytest.raises(RunnerError, match="not in the labels"):
        original_label({**label, "calls": [other]}, [change])


def test_impact_comparison_keeps_depth_and_diagnoses_missing_paths():
    label = {
        "target": "symbol:target",
        "direct": ["symbol:caller"],
        "transitive": [],
        "cycle": False,
    }
    response = {
        "truncated": False,
        "target": {"id": "symbol:9"},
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


def test_impact_names_dependants_of_members_as_a_cause():
    item = {
        "reason": "calls base.Base.work",
        "path_edges": [{"target": "symbol:3", "target_label": "base.Base.work"}],
    }
    assert "a member of the target" in extra_cause(item, {"id": "symbol:2"})
    assert extra_cause(item, {"id": "symbol:3"}) == "calls base.Base.work"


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
        with run_retrieval.protect_holdout("test", tmp_path / "elsewhere"):
            pytest.fail("An existing holdout report must block a second run")

    with pytest.raises(RunnerError, match="already exists"):
        start_holdout()
    assert report.read_text(encoding="utf-8") == '{"complete": true}'
    assert sorted(tmp_path.iterdir()) == [tmp_path / "elsewhere", report]
    assert not list((tmp_path / "elsewhere").iterdir())


def test_holdout_uses_only_the_dev_winner(tmp_path):
    with pytest.raises(RunnerError, match="dev split first"):
        run_retrieval.development_winner(tmp_path)
    report = tmp_path / "retrieval-dev.json"
    report.write_text('{"selection": {"mode": "hybrid"}}', encoding="utf-8")
    assert run_retrieval.development_winner(tmp_path) == ("hybrid", report)


def test_mode_selection_prefers_the_simpler_mode_in_a_tie():
    assert select_mode(
        {"keyword": 0.5, "semantic": 0.61, "hybrid": 0.7, "hybrid_graph": 0.703}
    ) == ("hybrid")
    assert select_mode({"keyword": 0.5, "semantic": 0.61, "hybrid": 0.7, "hybrid_graph": 0.71}) == (
        "hybrid_graph"
    )


def search_page(requested, **changes):
    page = {
        "mode": requested,
        "query": "q",
        "semantic_available": True,
        "effective_signals": sorted(MODE_SIGNALS[requested]),
        "embedding_model": None if requested == "keyword" else EMBEDDING_MODEL,
        "notice": None,
        "page": 1,
        "total": 0,
        "took_ms": 1,
        "items": [],
    }
    return {**page, **changes}


@pytest.mark.parametrize("mode", list(MODE_SIGNALS))
def test_each_query_records_its_signals_and_model(mode):
    class SearchAPI:
        def request(self, route, *, params):
            return search_page(mode)

    query = {"id": "x", "repo": "demo", "question": "q", "relevant": []}
    query["relevant"] = [{"path": "a.py", "symbol": "a.f", "line": 1}]
    result = evaluate_query(SearchAPI(), "demo", mode, query)
    assert set(result["effective_signals"]) == MODE_SIGNALS[mode]
    assert result["embedding_model"] == (None if mode == "keyword" else EMBEDDING_MODEL)


@pytest.mark.parametrize(
    ("mode", "changes"),
    [
        ("semantic", {"effective_signals": [], "embedding_model": None}),
        ("hybrid", {"effective_signals": ["keyword", "symbol"], "embedding_model": None}),
        ("hybrid_graph", {"effective_signals": ["keyword", "symbol", "graph"]}),
        ("hybrid", {"effective_signals": None}),
        ("semantic", {"embedding_model": "BAAI/bge-small-en-v1.5"}),
        ("keyword", {"mode": "hybrid"}),
    ],
)
def test_degraded_pages_are_rejected(mode, changes):
    run_retrieval.check_page(search_page(mode), mode, "q")
    with pytest.raises(RunnerError):
        run_retrieval.check_page(search_page(mode, **changes), mode, "q")


def test_a_failed_query_embedding_is_rejected_although_the_index_is_available(
    tmp_path, monkeypatch
):
    """The product itself, with stored vectors and a query model that fails."""
    from fastapi.testclient import TestClient

    from codeatlas.config import AppConfig
    from codeatlas.search import embeddings
    from codeatlas.server.app import create_app
    from codeatlas.server.security import SESSION_COOKIE

    class Model:
        external = False
        model_id = EMBEDDING_MODEL
        broken = False

        def embed_documents(self, texts):
            return np.ones((len(texts), 4), dtype=np.float32)

        def embed_query(self, text):
            if self.broken:
                raise embeddings.EmbeddingUnavailableError("the model failed")
            return np.ones(4, dtype=np.float32)

    model = Model()
    monkeypatch.setattr(embeddings, "_LOCAL", {})
    monkeypatch.setattr(embeddings, "_load_fastembed", lambda *args: model)
    monkeypatch.delenv(embeddings.EMBEDDINGS_ENV, raising=False)
    source = tmp_path / "source"
    source.mkdir()
    (source / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    app = create_app(AppConfig(home=tmp_path / "home"), session_token="t")  # noqa: S106
    with TestClient(app, base_url="http://127.0.0.1", cookies={SESSION_COOKIE: "t"}) as client:

        class ClientAPI(common.API):
            def __init__(self):
                self.client = client

            def request(self, route, *, method="GET", params=None, body=None, timeout=60):
                response = self.client.request(method, f"/api{route}", params=params, json=body)
                assert response.status_code < 400, response.text
                return response.json()

        api = ClientAPI()
        repo_id, job = api.import_path(source)
        assert api.require_embeddings(repo_id, job) == 1
        query = {
            "id": "x",
            "repo": "demo",
            "question": "f",
            "relevant": [{"path": "a.py", "symbol": "a.f", "line": 1}],
        }
        for mode in MODE_SIGNALS:
            assert evaluate_query(api, repo_id, mode, query)["metrics"]["file"]["mrr"] == 1
        model.broken = True
        evaluate_query(api, repo_id, "keyword", query)
        for mode in ("semantic", "hybrid", "hybrid_graph"):
            with pytest.raises(RunnerError, match="Degraded"):
                evaluate_query(api, repo_id, mode, query)


def test_incomplete_embeddings_stop_a_run():
    repo = {
        "name": "demo",
        "stats": {"embedded_chunks": 3},
        "capabilities": {"semantic_search": True, "semantic_reason": None},
    }

    class RepoAPI(common.API):
        def __init__(self):
            pass

        def request(self, route):
            return repo

    api = RepoAPI()
    assert api.require_embeddings("demo", {"errors": []}) == 3
    with pytest.raises(RunnerError, match="no model"):
        api.require_embeddings("demo", {"errors": [{"phase": "embed", "message": "no model"}]})
    repo["capabilities"]["semantic_reason"] = "covers 2 of 3 code chunks"
    with pytest.raises(RunnerError, match="2 of 3"):
        api.require_embeddings("demo", {"errors": []})


def test_reports_need_a_command_inputs_and_an_environment(tmp_path):
    data = {
        "command": "uv run x",
        "inputs": {"labels": {"a.json": "00ff"}},
        "environment": {"cpu": "test", "packages": {"numpy": "1"}},
        "value": 1,
    }
    for key in ("command", "inputs", "environment"):
        with pytest.raises(RunnerError, match=key):
            write_reports("demo", {**data, key: None}, ["# Demo"], tmp_path)
    assert not list(tmp_path.iterdir())
    write_reports("demo", data, ["# Demo"], tmp_path)
    assert read_json(tmp_path / "demo.json") == {
        "report": "demo",
        "raw_output": "demo.json",
        **data,
    }
    text = (tmp_path / "demo.md").read_text(encoding="utf-8")
    for part in ("uv run x", "a.json: 00ff", "packages / numpy: 1", "(demo.json)"):
        assert part in text


def test_runtime_measures_this_checkout_and_withholds_keys(tmp_path, monkeypatch):
    other = tmp_path / "other-venv"
    other.mkdir()
    (other / "codeatlas").write_text("#!/bin/sh\n", encoding="utf-8")
    (other / "codeatlas").chmod(0o755)
    monkeypatch.setenv("PATH", str(other))
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setenv("GROQ_API_KEY", "q")
    monkeypatch.setenv("CODEATLAS_EMBED_THREADS", "1")
    executable, env = runtime(tmp_path)
    assert not executable.startswith(str(other))
    assert env["CODEATLAS_EMBEDDINGS"] == "off"
    assert not {"GEMINI_API_KEY", "GROQ_API_KEY", "CODEATLAS_EMBED_THREADS"} & env.keys()
    _, env = runtime(tmp_path, keys=["GROQ_API_KEY"])
    assert env["GROQ_API_KEY"] == "q"
    assert "GEMINI_API_KEY" not in env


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
                "effective_signals": ["semantic"],
                "embedding_model": EMBEDDING_MODEL,
                "notice": None,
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


def test_benchmark_summary_keeps_min_median_max_and_unavailable_values():
    runs = [{"full": {"job_ms": value, "embed_ms": None}} for value in (5, 2, 10)]
    summary = summarize(runs, ("job_ms", "embed_ms"))
    assert summary["full"]["job_ms"] == {"min": 2, "median": 5, "max": 10}
    assert summary["full"]["embed_ms"] is None


def test_benchmark_edits_are_spread_over_the_repository():
    paths = [Path(f"{letter}{n}.py") for letter in "ab" for n in range(5)] + [Path("c.md")]
    assert select_edits(paths, 2) == [Path("a0.py"), Path("b0.py")]
    assert len(set(select_edits(paths, 10))) == 10
    assert select_edits(paths, 11)[-1] == Path("c.md")


def test_phase_clock_keeps_the_first_sight_and_the_size_of_the_embed_phase():
    clock = PhaseClock()
    for phase, done in (("parse", 0), ("embed", 0), ("embed", 4)):
        clock({"phase": phase, "status": "running", "progress": {"done": done, "total": 7}})
    first = clock.seen["embed"]
    clock({"phase": "embed", "status": "succeeded", "progress": {"done": 1, "total": 1}})
    assert clock.seen["embed"] == first
    assert clock.to_embed == 7


def test_ai_questions_stay_within_the_limit_and_off_the_held_out_split():
    questions = run_ai.load_questions()
    assert len(questions) <= run_ai.MAX_QUESTIONS
    assert sum(not q["answerable"] for q in questions) == 5
    held_out = {q["id"] for q in read_json(RETRIEVAL / "test.json")}
    assert not held_out & {q["id"] for q in questions}
    assert all(q["reference"] for q in questions if q["answerable"])


def ai_row(answerable, *, insufficient=False, removed=(), evidence=None, **claims):
    counts = {state: claims.get(state, 0) for state in run_ai.CLAIM_STATES}
    citations = [{"citations": [{}]} for _ in range(counts["supported"])]
    return {
        "answerable": answerable,
        "answer": {
            "insufficient_evidence": insufficient,
            "claims": citations,
            "validation": {**counts, "removed_citation_ids": list(removed)},
        },
        "evidence_in_context": evidence,
        "evidence_cited": evidence,
        "wall_ms": 1000,
        "first_text_ms": None,
        "usage": {"input_tokens": 10, "output_tokens": 2},
    }


def test_ai_metrics_count_failures_and_exclude_general_claims():
    rows = [
        ai_row(True, supported=3, unsupported=1, general=4, removed=["C9"], evidence=True),
        ai_row(True, insufficient=True, evidence=False),
        ai_row(False, insufficient=True),
        ai_row(False, supported=1),
        {"answerable": False, "answer": None},
    ]
    result = run_ai.aggregate(rows)
    assert (result["questions"], result["failed"]) == (5, 1)
    assert result["citation_validity_rate"] == pytest.approx(4 / 5)
    assert result["repository_claims"] == 5
    assert result["unsupported_claim_rate"] == pytest.approx(1 / 5)
    assert result["unanswerable"] == {"answered": 2, "declared_insufficient": 1}
    assert result["answerable"]["declared_insufficient"] == 1
    assert result["answerable"]["evidence_cited"] == 1
    assert result["first_text_ms"] == {}


def test_ai_judge_replies_are_validated():
    assert run_ai.parse_verdict('{"verdict": "correct", "reason": "r"}')["verdict"] == "correct"
    with pytest.raises(ValueError, match="unknown verdict"):
        run_ai.parse_verdict('{"verdict": "great"}')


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

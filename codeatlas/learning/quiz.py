"""Graph-derived multiple-choice questions (SPEC §13.1); no AI involved.

A question id encodes its kind and subject (``quiz:imports:12``), so the question, its
options and its answer key are recomputed from the graph when an answer is checked: the
answer never travels to the client before submission.
"""

from __future__ import annotations

from dataclasses import dataclass

from codeatlas.graph.model import RepoGraph
from codeatlas.learning.graphq import (
    CALLABLE_KINDS,
    callees,
    edge_citation,
    importers,
    node_label,
    stable_order,
)
from codeatlas.server.models.common import Citation
from codeatlas.server.models.learning import QuizOption, QuizQuestion

OPTIONS = 4
MAX_CORRECT = 2


@dataclass
class BuiltQuiz:
    question: QuizQuestion
    correct: list[str]
    explanation: str


def _assemble(
    qid: str,
    text_single: str,
    text_multi: str,
    correct: list[tuple[str, str]],
    distractors: list[tuple[str, str]],
    evidence: list[Citation],
    explanation: str,
) -> BuiltQuiz | None:
    correct = correct[:MAX_CORRECT]
    distractors = distractors[: OPTIONS - len(correct)]
    if not correct or not distractors:
        return None
    labels = dict(correct + distractors)
    order = stable_order(qid, labels)
    multiple = len(correct) > 1
    return BuiltQuiz(
        question=QuizQuestion(
            id=qid,
            origin="graph",
            question=text_multi if multiple else text_single,
            options=[QuizOption(id=o, text=labels[o]) for o in order],
            multiple=multiple,
            evidence=evidence,
        ),
        correct=sorted(o for o, _ in correct),
        explanation=explanation,
    )


def imports_quiz(graph: RepoGraph, file_node: str) -> BuiltQuiz | None:
    target = graph.nodes.get(file_node)
    if target is None or target.kind != "file" or not target.path:
        return None
    qid = f"quiz:imports:{file_node.split(':', 1)[1]}"
    found = importers(graph, file_node)
    pr = graph.pagerank("file")
    chosen = sorted(found, key=lambda f: (-pr.get(f, 0.0), node_label(graph, f)))[:MAX_CORRECT]
    pool = [
        n.id
        for n in graph.nodes.values()
        if n.kind == "file"
        and n.path
        and n.id != file_node
        and n.id not in found
        and n.language == target.language
    ]
    distractors = stable_order(qid, pool)
    evidence = [c for i, f in enumerate(chosen, 1) if (c := edge_citation(graph, found[f], i))]
    return _assemble(
        qid,
        f"Which file imports `{target.path}`?",
        f"Which files import `{target.path}`? Select all that apply.",
        [(f, node_label(graph, f)) for f in chosen],
        [(f, node_label(graph, f)) for f in distractors],
        evidence,
        f"The static import graph has {len(found)} file(s) importing `{target.path}`.",
    )


def calls_quiz(graph: RepoGraph, symbol_node: str) -> BuiltQuiz | None:
    sym = graph.nodes.get(symbol_node)
    if sym is None or sym.symbol_kind not in CALLABLE_KINDS:
        return None
    qid = f"quiz:calls:{symbol_node.split(':', 1)[1]}"
    found = callees(graph, symbol_node)
    spr = graph.pagerank("symbol")
    chosen = sorted(found, key=lambda s: (-spr.get(s, 0.0), node_label(graph, s)))[:MAX_CORRECT]
    pool = [
        n.id
        for n in graph.nodes.values()
        if n.kind == "symbol"
        and n.symbol_kind in CALLABLE_KINDS
        and n.id != symbol_node
        and n.id not in found
        and not n.is_test
    ]
    distractors = stable_order(qid, pool)
    qn = node_label(graph, symbol_node)
    evidence = [
        c for i, s in enumerate(chosen, 1) if (c := edge_citation(graph, found[s], i, symbol=qn))
    ]
    return _assemble(
        qid,
        f"What does `{qn}` call?",
        f"Which of these does `{qn}` call? Select all that apply.",
        [(s, node_label(graph, s)) for s in chosen],
        [(s, node_label(graph, s)) for s in distractors],
        evidence,
        f"The static call graph has {len(found)} resolved call(s) from `{qn}`.",
    )


def endpoint_quiz(graph: RepoGraph, symbol_node: str) -> BuiltQuiz | None:
    handled = [ep for ep in graph.endpoints if ep.handler == symbol_node]
    if not handled:
        return None
    qid = f"quiz:endpoint:{symbol_node.split(':', 1)[1]}"
    qn = node_label(graph, symbol_node)
    others = [ep for ep in graph.endpoints if ep.handler != symbol_node]
    distractors = stable_order(qid, [f"endpoint:{ep.id}" for ep in others])
    label = {f"endpoint:{ep.id}": f"{ep.method} {ep.path}" for ep in graph.endpoints}
    evidence = [
        Citation(
            id=f"G{i}",
            path=ep.file_path,
            start_line=ep.line,
            end_line=ep.line,
            symbol=qn,
            commit=graph.commit,
        )
        for i, ep in enumerate(handled[:MAX_CORRECT], 1)
    ]
    return _assemble(
        qid,
        f"Which endpoint is handled by `{qn}`?",
        f"Which endpoints are handled by `{qn}`? Select all that apply.",
        [(f"endpoint:{ep.id}", label[f"endpoint:{ep.id}"]) for ep in handled],
        [(d, label[d]) for d in distractors],
        evidence,
        f"`{qn}` is registered as the handler of {len(handled)} endpoint(s).",
    )


def build_quiz(graph: RepoGraph, qid: str) -> BuiltQuiz | None:
    parts = qid.split(":")
    if len(parts) != 3 or parts[0] != "quiz" or not parts[2].isdigit():
        return None
    kind, num = parts[1], parts[2]
    if kind == "imports":
        return imports_quiz(graph, f"file:{num}")
    if kind == "calls":
        return calls_quiz(graph, f"symbol:{num}")
    if kind == "endpoint":
        return endpoint_quiz(graph, f"symbol:{num}")
    return None

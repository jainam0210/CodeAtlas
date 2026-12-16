"""Exercises checked against the graph (SPEC §13.1): trace a call path, locate a handler
or definition, predict the direct impact of a change. Ids encode the subject, so checks
recompute the expected answer from the current graph."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from codeatlas.graph.model import RepoGraph
from codeatlas.learning.graphq import (
    callees,
    importers,
    node_citation,
    node_label,
    resolve_answer,
)
from codeatlas.server.models.common import Citation
from codeatlas.server.models.learning import Exercise


@dataclass
class CheckResult:
    correct: bool
    score: float
    expected: list[str]
    explanation: str
    evidence: list[Citation]


def trace_exercise(graph: RepoGraph, source: str, target: str, length: int) -> Exercise:
    return Exercise(
        id=f"ex:trace:{source.split(':', 1)[1]}:{target.split(':', 1)[1]}",
        kind="trace",
        prompt=(
            f"Trace a static call path from `{node_label(graph, source)}` to "
            f"`{node_label(graph, target)}`. List each function in order."
        ),
        target=source,
        answer_format="path",
        deterministic_check=True,
        hint=f"The shortest path has {length} call(s). Follow the calls inside each function.",
    )


def locate_endpoint_exercise(graph: RepoGraph, endpoint_id: int) -> Exercise | None:
    ep = next((e for e in graph.endpoints if e.id == endpoint_id), None)
    if ep is None or ep.handler is None:
        return None
    return Exercise(
        id=f"ex:locate:endpoint:{endpoint_id}",
        kind="locate",
        prompt=f"Which function handles `{ep.method} {ep.path}`?",
        target=None,
        answer_format="node",
        deterministic_check=True,
        hint=f"Search for the route path `{ep.path}`.",
    )


def locate_symbol_exercise(graph: RepoGraph, symbol_node: str) -> Exercise | None:
    sym = graph.nodes.get(symbol_node)
    if sym is None or sym.file_node is None:
        return None
    return Exercise(
        id=f"ex:locate:symbol:{symbol_node.split(':', 1)[1]}",
        kind="locate",
        prompt=f"Which file defines `{node_label(graph, symbol_node)}`?",
        target=None,
        answer_format="node",
        deterministic_check=True,
        hint="Use symbol search, then open the definition.",
    )


MAX_EXERCISE_ANSWERS = 50


def impact_exercise(graph: RepoGraph, file_node: str) -> Exercise | None:
    if not 0 < len(importers(graph, file_node)) <= MAX_EXERCISE_ANSWERS:
        return None
    return Exercise(
        id=f"ex:impact:{file_node.split(':', 1)[1]}",
        kind="predict_impact",
        prompt=(
            f"If the public interface of `{node_label(graph, file_node)}` changed, which files "
            "would be affected first? List the files that import it directly."
        ),
        target=file_node,
        answer_format="nodes",
        deterministic_check=True,
        hint="Look at the incoming import edges of this file in the file graph.",
    )


def _shortest_call_path(graph: RepoGraph, source: str, target: str) -> list[str] | None:
    import networkx as nx

    g = graph.digraph(frozenset({"calls"}))
    if source not in g or target not in g:
        return None
    try:
        return list(nx.shortest_path(g, source, target))
    except nx.NetworkXNoPath:
        return None


def check_exercise(graph: RepoGraph, exercise_id: str, answer: list[str]) -> CheckResult | None:
    parts = exercise_id.split(":")
    resolved_items = {a: resolve_answer(graph, a) for a in answer}
    resolved = [r for a in answer if (r := resolved_items[a]) is not None]
    if len(parts) == 4 and parts[1] == "trace" and parts[2].isdigit() and parts[3].isdigit():
        source, target = f"symbol:{parts[2]}", f"symbol:{parts[3]}"
        expected = _shortest_call_path(graph, source, target)
        if expected is None:
            return None
        valid = (
            len(resolved) == len(answer) >= 2
            and resolved[0] == source
            and resolved[-1] == target
            and all(v in callees(graph, u) for u, v in itertools.pairwise(resolved))
        )
        return CheckResult(
            correct=valid,
            score=1.0 if valid else 0.0,
            expected=expected,
            explanation=(
                "Every step is a call in the static call graph."
                if valid
                else "At least one step is not a call in the static call graph, or the path "
                "does not start and end at the requested functions."
            ),
            evidence=[c for i, n in enumerate(expected, 1) if (c := node_citation(graph, n, i))],
        )
    if len(parts) == 4 and parts[1] == "locate" and parts[3].isdigit():
        if parts[2] == "endpoint":
            ep = next((e for e in graph.endpoints if e.id == int(parts[3])), None)
            if ep is None or ep.handler is None:
                return None
            expected_node = cited = ep.handler
            what = f"`{ep.method} {ep.path}` is handled by `{node_label(graph, ep.handler)}`."
        elif parts[2] == "symbol":
            sym = graph.nodes.get(f"symbol:{parts[3]}")
            if sym is None or sym.file_node is None:
                return None
            expected_node, cited = sym.file_node, sym.id
            what = (
                f"`{node_label(graph, sym.id)}` is defined in `{node_label(graph, sym.file_node)}`."
            )
        else:
            return None
        ok = resolved[:1] == [expected_node] and len(answer) == 1
        cite = node_citation(graph, cited, 1)
        return CheckResult(
            correct=ok,
            score=1.0 if ok else 0.0,
            expected=[expected_node],
            explanation=what,
            evidence=[cite] if cite else [],
        )
    if len(parts) == 3 and parts[1] == "impact" and parts[2].isdigit():
        file_node = f"file:{parts[2]}"
        if file_node not in graph.nodes:
            return None
        found = importers(graph, file_node)
        expected_set = set(found)
        given = set(resolved)
        if not 0 < len(expected_set) <= MAX_EXERCISE_ANSWERS:
            return None
        unknown = sum(r is None for r in resolved_items.values())
        score = round(len(expected_set & given) / (len(expected_set | given) + unknown), 4)
        from codeatlas.learning.graphq import edge_citation

        evidence = [
            c for i, f in enumerate(sorted(found), 1) if (c := edge_citation(graph, found[f], i))
        ]
        return CheckResult(
            correct=given == expected_set and unknown == 0,
            score=score,
            expected=sorted(expected_set),
            explanation=(
                f"{len(expected_set)} file(s) import `{node_label(graph, file_node)}` directly. "
                "The score compares the two sets and counts unknown entries as mistakes."
            ),
            evidence=evidence[:10],
        )
    return None

"""Export envelopes (SPEC §14) shared by ``GET /export`` and ``codeatlas export``.

Phase 1 produces JSON for ``architecture``, ``dependencies`` and ``normalized``. The other
kinds, and Markdown, depend on Phase 2 features and raise
:class:`ExportNotImplementedError`.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any

from codeatlas import __version__
from codeatlas.graph.architecture import architecture
from codeatlas.graph.model import RepoGraph
from codeatlas.graph.views import scoped_graph
from codeatlas.store.index_store import get_meta, normalized_dump

PHASE1_JSON_KINDS = frozenset({"architecture", "dependencies", "normalized"})


class ExportNotImplementedError(Exception):
    def __init__(self, kind: str, fmt: str) -> None:
        super().__init__(f"export of {kind} as {fmt}")
        self.kind = kind
        self.fmt = fmt


def build_export(
    kind: str,
    fmt: str,
    *,
    repo_id: str,
    repo_name: str,
    conn: sqlite3.Connection,
    graph: RepoGraph,
    group_depth: int,
) -> dict[str, Any]:
    if fmt != "json" or kind not in PHASE1_JSON_KINDS:
        raise ExportNotImplementedError(kind, fmt)
    payload: Any
    if kind == "architecture":
        payload = architecture(graph, repo_id=repo_id, group_depth=group_depth).model_dump(
            mode="json"
        )
    elif kind == "dependencies":
        total = sum(1 for n in graph.nodes.values() if n.kind in ("file", "external"))
        payload = scoped_graph(
            graph,
            view="file",
            focus=None,
            depth=1,
            direction="both",
            node_types=None,
            edge_types=None,
            min_confidence="unresolved",
            max_nodes=max(total, 1),
        ).model_dump(mode="json")
    else:
        payload = normalized_dump(conn)
    return {
        "kind": kind,
        "schema_version": 1,
        "repo_id": repo_id,
        "repo_name": repo_name,
        "commit": get_meta(conn, "indexed_commit") or None,
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "codeatlas_version": __version__,
        "payload": payload,
    }


def suggested_filename(repo_id: str, kind: str, fmt: str) -> str:
    return f"{repo_id}-{kind}.{fmt}"

"""Score independently labelled declarations and typed edges against CLI exports."""

import argparse
import tempfile
from pathlib import Path

from evals.common import (
    diff_sets,
    entrypoint,
    environment,
    fixture_labels,
    fixture_source,
    normalized,
    runtime,
    serve,
    stat,
    write_reports,
)

EDGE_TYPES = ("imports", "calls", "inherits", "implements")
DECLARATION_KINDS = {
    "class",
    "interface",
    "struct",
    "enum",
    "trait",
    "function",
    "method",
    "type",
}


def score(label, payload):
    actual_symbols = {
        (s["path"], s["qualified_name"], s["kind"], s["start_line"])
        for s in payload["symbols"]
        if s["kind"] in DECLARATION_KINDS
    }
    expected_symbols = {
        (s["file"], s["qualified_name"], s["kind"], s["line"]) for s in label["symbols"]
    }
    edges = {}
    for kind in EDGE_TYPES:
        rows = [edge for edge in payload["edges"] if edge["type"] == kind]
        actual = {(e["src"], e["dst"], e["confidence"]) for e in rows}
        expected = {(e["src"], e["dst"], e["confidence"]) for e in label.get(kind, [])}
        unresolved = sum(e["confidence"] == "unresolved" for e in rows)
        edges[kind] = {
            **diff_sets(expected, actual),
            "exported_edges": len(rows),
            "unresolved_edges": unresolved,
            "unresolved_rate": unresolved / len(rows) if rows else None,
            "expected_unresolved_rate": (
                sum(e[2] == "unresolved" for e in expected) / len(expected) if expected else None
            ),
        }
    return {"declarations": diff_sets(expected_symbols, actual_symbols), **edges}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    labels = fixture_labels()
    results = {}
    with tempfile.TemporaryDirectory(prefix="codeatlas-static-") as tmp:
        workdir = Path(tmp)
        executable, env = runtime(workdir)
        with serve(executable, env) as (api, _):
            for label in labels:
                repo_id, _ = api.import_path(fixture_source(label, workdir))
                payload = normalized(executable, env, repo_id)
                results[label["language"]] = {
                    "export": payload,
                    "metrics": score(label, payload),
                }
        metadata = environment(executable, env)

    lines = [
        "# Static analysis evaluation",
        "",
        "An edge match requires its type, endpoints and confidence to agree. "
        "A declaration match requires its file, qualified name, kind and starting line to agree.",
        "",
        "| Language | Label | TP | FP | FN | Precision | Recall | F1 | Unresolved rate |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for lang, result in results.items():
        for name, metrics in result["metrics"].items():
            lines.append(
                f"| {lang} | {name} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} "
                f"| {stat(metrics['precision'])} | {stat(metrics['recall'])} "
                f"| {stat(metrics['f1'])} | {stat(metrics.get('unresolved_rate'))} |"
            )
    write_reports("static", {"environment": metadata, "languages": results}, lines)


if __name__ == "__main__":
    entrypoint(main)

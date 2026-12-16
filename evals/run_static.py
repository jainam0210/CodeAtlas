"""Score independently labelled declarations and typed edges against CLI exports."""

import argparse
import tempfile
from pathlib import Path

from evals.common import (
    EDGE_TYPES,
    FIXTURES,
    RESULTS,
    RunnerError,
    canonical_label,
    canonical_payload,
    command,
    diff_sets,
    entrypoint,
    environment,
    file_inputs,
    fixture_labels,
    fixture_source,
    normalized,
    prf,
    read_json,
    runtime,
    serve,
    stat,
    write_reports,
)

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
MATCHES = ("target_match", "full_match")
#: Every label changed after the first run, with its original value and the reason (SPEC §18.1).
LABEL_CHANGES = FIXTURES / "label_changes.json"


def original_label(label, changes):
    """The label as it was before the recorded changes."""
    original = {**label}
    for change in (c for c in changes if c["language"] == label["language"]):
        rows = original[change["section"]]
        if rows.count(change["current"]) != 1:
            raise RunnerError(f"A recorded label change is not in the labels: {change['current']}")
        original[change["section"]] = [
            change["original"] if row == change["current"] else row for row in rows
        ]
    return original


def score_edges(expected_rows, rows):
    """Both metrics of SPEC §18.1 for one edge type.

    ``target_match`` ignores the confidence, so it counts resolution errors only.
    ``full_match`` also needs the labelled confidence. A correct target with another
    confidence is one false positive and one false negative there, and is listed in
    ``confidence_disagreements``.
    """
    actual = {(e["src"], e["dst"], e["confidence"]) for e in rows}
    expected = {(e["src"], e["dst"], e["confidence"]) for e in expected_rows}
    labelled, reported = {}, {}
    for edges, by_target in ((expected, labelled), (actual, reported)):
        for src, dst, confidence in edges:
            by_target.setdefault((src, dst), set()).add(confidence)
    unresolved = sum(e["confidence"] == "unresolved" for e in rows)
    return {
        "target_match": diff_sets(set(labelled), set(reported)),
        "full_match": diff_sets(expected, actual),
        "confidence_disagreements": [
            {
                "src": target[0],
                "dst": target[1],
                "expected": sorted(labelled[target]),
                "actual": sorted(reported[target]),
            }
            for target in sorted(labelled.keys() & reported.keys())
            if labelled[target] != reported[target]
        ],
        "exported_edges": len(rows),
        "unresolved_edges": unresolved,
        "unresolved_rate": unresolved / len(rows) if rows else None,
        "expected_unresolved_rate": (
            sum(e[2] == "unresolved" for e in expected) / len(expected) if expected else None
        ),
    }


def score(label, payload):
    label, payload = canonical_label(label), canonical_payload(payload)
    actual_symbols = {
        (s["path"], s["qualified_name"], s["kind"], s["start_line"])
        for s in payload["symbols"]
        if s["kind"] in DECLARATION_KINDS
    }
    expected_symbols = {
        (s["file"], s["qualified_name"], s["kind"], s["line"]) for s in label["symbols"]
    }
    edges = {
        kind: score_edges(
            label.get(kind, []), [edge for edge in payload["edges"] if edge["type"] == kind]
        )
        for kind in EDGE_TYPES
    }
    return {"declarations": diff_sets(expected_symbols, actual_symbols), "edges": edges}


def total(rows):
    return prf(*(sum(row[key] for row in rows) for key in ("tp", "fp", "fn")))


def totals(languages):
    """Micro-averages: the counts of all languages added up."""
    scores = [result["metrics"] for result in languages.values()]
    edges = {
        kind: {match: total([s["edges"][kind][match] for s in scores]) for match in MATCHES}
        for kind in EDGE_TYPES
    }
    edges["all"] = {match: total([edges[kind][match] for kind in EDGE_TYPES]) for match in MATCHES}
    return {"declarations": total([s["declarations"] for s in scores]), "edges": edges}


def cells(metrics):
    counts = " | ".join(str(metrics[key]) for key in ("tp", "fp", "fn"))
    return f"{counts} | " + " | ".join(stat(metrics[key]) for key in ("precision", "recall", "f1"))


def table(title, rows):
    return [
        "",
        f"## {title}",
        "",
        "| Language | Label | TP | FP | FN | Precision | Recall | F1 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        *(f"| {lang} | {name} | {cells(metrics)} |" for lang, name, metrics in rows),
    ]


def label_comparison(languages, overall, original):
    """Both label sets scored on the same exports."""
    rows = [("**all**", k) for k, edge in overall["edges"].items() if edge["full_match"]["tp"]] + [
        (lang, "calls") for lang in original["languages"]
    ]
    lines = [
        "",
        "## Original and current labels",
        "",
        f"{original['changes']} call labels were changed after the first run. Both label sets are "
        "scored on the same exports. The tables after this one use the current labels. "
        "Languages without a changed label are left out here.",
        "",
        "| Language | Label | Target F1, original | Target F1, current | Full F1, original "
        "| Full F1, current |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for lang, kind in rows:
        if lang == "**all**":
            before, after = original["totals"], overall
        else:
            before, after = original["languages"][lang], languages[lang]["metrics"]
        values = [
            stat(scores["edges"][kind][match]["f1"])
            for match in MATCHES
            for scores in (before, after)
        ]
        lines.append(f"| {lang} | {kind} | {' | '.join(values)} |")
    return lines


def summary(languages, overall, original):
    lines = [
        "# Static analysis evaluation",
        "",
        "Qualified names compare equal whether `.` or `::` separates their components. File paths "
        "are exact. A declaration match requires its file, qualified name, kind and starting line "
        "to agree. Totals add up the counts of all languages.",
    ]
    lines += label_comparison(languages, overall, original)
    results = {**{k: v["metrics"] for k, v in languages.items()}, "**all**": overall}
    lines += table("Declarations", [(k, "declarations", r["declarations"]) for k, r in
                                    results.items()])  # fmt: skip
    titles = {
        "target_match": "Edges: target match (source and destination, confidence ignored)",
        "full_match": "Edges: full match (source, destination and confidence)",
    }
    for match, title in titles.items():
        rows = [
            (lang, kind, result["edges"][kind][match])
            for lang, result in results.items()
            for kind in result["edges"]
            if any(result["edges"][kind][match][key] for key in ("tp", "fp", "fn"))
        ]
        lines += table(title, rows)
    lines += [
        "",
        "## Unresolved rate",
        "",
        "Share of exported edges with confidence `unresolved`, beside the share in the labels.",
        "",
        "| Language | Edge type | Exported | Unresolved | Rate | Labelled rate |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    details = []
    for lang, result in languages.items():
        declarations = result["metrics"]["declarations"]
        details += [
            f"- {lang}, declarations, {what}: `{' '.join(map(str, row))}`"
            for what, key in (("extra", "false_positives"), ("missing", "false_negatives"))
            for row in declarations[key]
        ]
        for kind, edge in result["metrics"]["edges"].items():
            if edge["exported_edges"]:
                lines.append(
                    f"| {lang} | {kind} | {edge['exported_edges']} | {edge['unresolved_edges']} "
                    f"| {stat(edge['unresolved_rate'])} "
                    f"| {stat(edge['expected_unresolved_rate'])} |"
                )
            details += [
                f"- {lang}, {kind}, {what} target: `{src}` → `{dst}`"
                for what, key in (("extra", "false_positives"), ("missing", "false_negatives"))
                for src, dst in edge["target_match"][key]
            ]
            details += [
                f"- {lang}, {kind}, confidence: `{row['src']}` → `{row['dst']}` is "
                f"{'/'.join(row['actual'])}, labelled {'/'.join(row['expected'])}"
                for row in edge["confidence_disagreements"]
            ]
    return [*lines, "", "## Every disagreement", "", *(details or ["None."])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    changes = read_json(LABEL_CHANGES)
    results, originals = {}, {}
    with tempfile.TemporaryDirectory(prefix="codeatlas-static-") as tmp:
        workdir = Path(tmp)
        executable, env = runtime(workdir)
        metadata = environment(executable, env)
        with serve(executable, env) as (api, _):
            for label in fixture_labels():
                repo_id, _ = api.import_path(fixture_source(label, workdir))
                payload = normalized(executable, env, repo_id)
                results[label["language"]] = {
                    "export": payload,
                    "metrics": score(label, payload),
                }
                originals[label["language"]] = {
                    "metrics": score(original_label(label, changes), payload)
                }
    overall = totals(results)
    original = {
        "changes": len(changes),
        "totals": totals(originals),
        "languages": {
            lang: result["metrics"]
            for lang, result in originals.items()
            if any(change["language"] == lang for change in changes)
        },
    }
    write_reports(
        "static",
        {
            "command": command("evals.run_static"),
            "inputs": {
                "labels": file_inputs(*sorted(FIXTURES.glob("*/expected.json")), LABEL_CHANGES)
            },
            "environment": metadata,
            "totals": overall,
            "original_labels": original,
            "languages": results,
        },
        summary(results, overall, original),
        args.out,
    )


if __name__ == "__main__":
    entrypoint(main)

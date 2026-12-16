"""Compare the HTTP impact graph with hand-labelled reverse reachability."""

import argparse
import tempfile
from collections import deque
from functools import cache
from pathlib import Path

from evals.common import (
    FIXTURES,
    RESULTS,
    RunnerError,
    canonical_label,
    canonical_name,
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
    runtime,
    serve,
    stat,
    write_reports,
)

PARAMS = {"depth": 5, "min_confidence": "inferred", "max_nodes": 2000}
EDGE_TYPES = {"imports", "calls", "inherits", "implements", "references"}


def symbol_ids(api, route, files):
    page = 1
    by_id = {}
    while True:
        listing = api.request(f"{route}/symbols", params={"page": page, "page_size": 200})
        for row in listing["items"]:
            by_id[f"symbol:{row['id']}"] = f"symbol:{canonical_name(row['qualified_name'], files)}"
        if page * listing["page_size"] >= listing["total"]:
            return by_id
        if not listing["items"] or listing["page_size"] <= 0:
            raise RunnerError("The CodeAtlas symbol API stopped before its reported total.")
        page += 1


def extra_cause(item, target):
    """Why the product reported a node that the labels do not contain."""
    edges = item.get("path_edges")
    if edges and edges[-1]["target"] != target["id"]:
        return (
            f"{item['reason']} ({edges[-1]['target_label']} is a member of the target; the labels "
            "count only dependants of the target itself)"
        )
    return item["reason"]


def score_impact(label, response, canonical, diagnose):
    if response is not None and response["truncated"]:
        raise RunnerError(f"Impact response for {label['target']} was truncated.")
    reasons = {}
    scores = {}
    for category in ("direct", "transitive"):
        expected = set(label[category])
        actual_rows = response[category] if response is not None else []
        actual = {canonical(item["id"]): item for item in actual_rows}
        scores[category] = diff_sets(expected, set(actual))
        for member in scores[category]["false_positives"]:
            reasons[f"{category} FP {member}"] = extra_cause(actual[member], response["target"])
        other = response["transitive" if category == "direct" else "direct"] if response else []
        off_depth = {canonical(item["id"]) for item in other}
        for member in scores[category]["false_negatives"]:
            if response is None:
                cause = "The target was absent from the index."
            elif member in off_depth:
                cause = "The node appeared in the other depth category."
            else:
                cause = diagnose(member)
            reasons[f"{category} FN {member}"] = cause
    actual_cycle = None if response is None else bool(response["cycle_warning"])
    return {
        "target": label["target"],
        "metrics": scores,
        "discrepancy_reasons": reasons,
        "cycle_expected": label["cycle"],
        "cycle_actual": actual_cycle,
        "response": response,
    }


def path_diagnostics(label, payload, target):
    """Find a missing export edge along a hand-labelled path for each missed dependant."""
    locations = {s["qualified_name"]: s["file"] for s in label["symbols"]}
    target_file = (
        f"file:{locations[target.removeprefix('symbol:')]}"
        if target.startswith("symbol:")
        else target
    )
    expected_incoming = {}
    for kind in ("imports", "calls", "inherits", "implements"):
        prefix = "file" if kind == "imports" else "symbol"
        for edge in label.get(kind, ()):
            if edge["confidence"] == "unresolved":
                continue
            source, destination = f"{prefix}:{edge['src']}", f"{prefix}:{edge['dst']}"
            arrival = target if kind == "imports" and destination == target_file else destination
            expected_incoming.setdefault(arrival, []).append(
                (source, (kind, edge["src"], edge["dst"]))
            )

    exported = {
        (e["type"], e["src"], e["dst"])
        for e in payload["edges"]
        if e["type"] in EDGE_TYPES and e["confidence"] != "unresolved"
    }
    paths = {target: ()}
    pending = deque([target])
    while pending:
        node = pending.popleft()
        for source, edge in expected_incoming.get(node, ()):
            if source in paths:
                continue
            paths[source] = (edge, *paths[node])
            pending.append(source)

    def diagnose(member):
        route = paths.get(member, ())
        missing = [
            f"{kind} {src} → {dst}" for kind, src, dst in route if (kind, src, dst) not in exported
        ]
        if missing:
            return "Normalized export lacks a qualifying edge on the labelled path: " + ", ".join(
                missing
            )
        if route:
            return "The labelled path is in the export but the impact response omitted the node."
        return "No qualifying dependency path was returned for this labelled node."

    return diagnose


def evaluate(api, route, label, payload):
    label, payload = canonical_label(label), canonical_payload(payload)
    files = {s["path"] for s in payload["symbols"]}
    nodes = api.request(f"{route}/graph", params={"view": "file", "max_nodes": 2000})
    if nodes["truncated"]:
        raise RunnerError(f"The file graph for {label['language']} was truncated.")
    by_id = {
        node["id"]: f"file:{node['path']}"
        for node in nodes["nodes"]
        if node["kind"] == "file" and node["path"] is not None
    }
    by_id.update(symbol_ids(api, route, files))
    ids = {}
    for identifier, name in by_id.items():
        ids.setdefault(name, []).append(identifier)

    @cache
    def canonical(identifier):
        if identifier in by_id:
            return by_id[identifier]
        if identifier.startswith("symbol:"):
            sid = int(identifier.split(":", 1)[1])
            symbol = api.request(f"{route}/symbols/{sid}")
            return f"symbol:{canonical_name(symbol['qualified_name'], files)}"
        raise RunnerError(f"Impact returned an unknown graph node {identifier}.")

    cases = []
    for target in label["impact"]:
        matched_ids = ids.get(target["target"], ())
        identifier = matched_ids[0] if len(matched_ids) == 1 else None
        response = (
            api.request(f"{route}/impact", params={**PARAMS, "target": identifier})
            if identifier
            else None
        )
        if response is not None and response["target"]["id"] != identifier:
            raise RunnerError("Impact returned a different target from the one requested.")
        case = score_impact(
            target, response, canonical, path_diagnostics(label, payload, target["target"])
        )
        if len(matched_ids) > 1:
            case["discrepancy_reasons"] = dict.fromkeys(
                case["discrepancy_reasons"], "The index returned ambiguous IDs for the target."
            )
        cases.append(case)
    totals = {
        kind: prf(
            *(sum(case["metrics"][kind][key] for case in cases) for key in ("tp", "fp", "fn"))
        )
        for kind in ("direct", "transitive")
    }
    return {"cases": cases, "metrics": totals}


def summary(results, overall):
    lines = [
        "# Impact evaluation",
        "",
        "Reverse impact at depth 5, with the default edge types and minimum inferred confidence. "
        "Five labelled targets per language. Totals add up the counts of all languages.",
        "",
        "| Language | Dependants | TP | FP | FN | Precision | Recall | F1 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    rows = {**{lang: result["metrics"] for lang, result in results.items()}, "**all**": overall}
    for lang, metrics_by_depth in rows.items():
        for depth, metrics in metrics_by_depth.items():
            lines.append(
                f"| {lang} | {depth} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} "
                f"| {stat(metrics['precision'])} | {stat(metrics['recall'])} "
                f"| {stat(metrics['f1'])} |"
            )
    cases = [(lang, case) for lang, result in results.items() for case in result["cases"]]
    agreed = sum(case["cycle_expected"] == case["cycle_actual"] for _, case in cases)
    lines += [
        "",
        f"The cycle warning agrees with the label for {agreed} of {len(cases)} targets.",
        "",
        "## Every discrepancy and its cause",
        "",
    ]
    details = [
        f"- {lang}, target `{case['target']}`: {what}. {cause}"
        for lang, case in cases
        for what, cause in case["discrepancy_reasons"].items()
    ]
    details += [
        f"- {lang}, target `{case['target']}`: cycle warning is {case['cycle_actual']}, "
        f"labelled {case['cycle_expected']}."
        for lang, case in cases
        if case["cycle_expected"] != case["cycle_actual"]
    ]
    return [*lines, *(details or ["None."])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    results = {}
    with tempfile.TemporaryDirectory(prefix="codeatlas-impact-") as tmp:
        workdir = Path(tmp)
        executable, env = runtime(workdir)
        metadata = environment(executable, env)
        with serve(executable, env) as (api, _):
            for label in fixture_labels():
                repo_id, _ = api.import_path(fixture_source(label, workdir))
                results[label["language"]] = evaluate(
                    api,
                    f"/repos/{repo_id}",
                    label,
                    normalized(executable, env, repo_id),
                )
    overall = {
        depth: prf(
            *(
                sum(result["metrics"][depth][key] for result in results.values())
                for key in ("tp", "fp", "fn")
            )
        )
        for depth in ("direct", "transitive")
    }
    write_reports(
        "impact",
        {
            "command": command("evals.run_impact"),
            "inputs": {
                "parameters": PARAMS,
                "labels": file_inputs(*sorted(FIXTURES.glob("*/expected.json"))),
            },
            "environment": metadata,
            "totals": overall,
            "languages": results,
        },
        summary(results, overall),
        args.out,
    )


if __name__ == "__main__":
    entrypoint(main)

"""Deterministic repository overview (SPEC §12): facts extracted from the index, the graph
and manifest data, each with evidence. Nothing here calls an AI provider or runs code;
README and Makefile text is read as data only."""

from __future__ import annotations

import json
import posixpath
import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any, cast, get_args

from codeatlas.ai.context import public_graph
from codeatlas.ai.redaction import redact
from codeatlas.graph.architecture import architecture, integration_category
from codeatlas.graph.model import RepoGraph
from codeatlas.overview.frameworks import ENDPOINT_FRAMEWORKS, match_framework
from codeatlas.server.models.common import Evidence
from codeatlas.server.models.overview import (
    BuildInstruction,
    CycleSummary,
    EndpointInfo,
    EntryPoint,
    EntryPointKind,
    ExternalDependency,
    ExtractedOverview,
    Framework,
    ImportantFile,
    LanguageBreakdown,
    ModuleRank,
    StartingPoint,
    StructureEntry,
)
from codeatlas.server.source_service import _read_indexed
from codeatlas.store.app_store import RepoRow

README_NAMES = ("README.md", "README.rst", "README.txt", "README", "readme.md", "Readme.md")
MAKEFILE_NAMES = ("Makefile", "makefile", "GNUmakefile")
TEST_DIR_NAMES = frozenset({"test", "tests", "__tests__", "testing", "spec", "specs", "e2e"})
NON_PACKAGE_ECOSYSTEMS = frozenset({"stdlib", "system"})
MAX_STRUCTURE_CHILDREN = 25
MAX_DESCRIPTION = 600
BUILD_HEADINGS = re.compile(
    r"\b(install|installation|build|building|setup|set up|getting started|quick ?start|"
    r"usage|running|run|develop|development|test|testing)\b",
    re.I,
)
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_RST_UNDERLINE = re.compile(r"^([=\-~^\"'`#*+])\1{2,}\s*$")
_MAKE_TARGET = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)\s*:(?![=:])")
_ENTRY_KINDS = frozenset(get_args(EntryPointKind.__value__))


# -- text helpers ------------------------------------------------------------------------------
def plain_text(markdown: str) -> str:
    """Markdown/RST paragraph -> plain text (links keep their label, markup is dropped)."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", markdown)  # images
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)  # links
    text = re.sub(r"<[^>]{0,200}>", "", text)  # inline HTML
    text = re.sub(r"[*_]{1,3}([^*_]+)[*_]{1,3}", r"\1", text)
    text = text.replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def readme_paragraph(text: str) -> tuple[str, int, int] | None:
    """First prose paragraph: skips headings, badges, HTML blocks and code fences."""
    lines = redact(text)[0].splitlines()
    in_fence = False
    start: int | None = None
    buf: list[str] = []
    for i, raw in enumerate(lines, start=1):
        line = raw.strip()
        if line.startswith(("```", "~~~")):
            in_fence = not in_fence
            if buf:
                break
            continue
        if in_fence:
            continue
        nxt = lines[i].strip() if i < len(lines) else ""
        is_heading = bool(_MD_HEADING.match(line)) or bool(_RST_UNDERLINE.match(nxt) and line)
        skip = (
            not line
            or is_heading
            or bool(_RST_UNDERLINE.match(line))
            or line.startswith(("<", "[![", "![", "|", ">", ".. "))
        )
        if skip:
            if buf:
                break
            continue
        if start is None:
            start = i
        buf.append(line)
    if not buf or start is None:
        return None
    para = plain_text(" ".join(buf))
    if not para:
        return None
    if len(para) > MAX_DESCRIPTION:
        para = para[: MAX_DESCRIPTION - 1].rsplit(" ", 1)[0] + "…"
    return para, start, start + len(buf) - 1


def readme_sections(text: str) -> list[tuple[str, int, list[str]]]:
    """(heading, line, body lines) for Markdown and RST headings."""
    lines = text.splitlines()
    out: list[tuple[str, int, list[str]]] = []
    current: tuple[str, int, list[str]] | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        heading: str | None = None
        m = _MD_HEADING.match(line.strip())
        if m:
            heading = m.group(2)
        elif (
            line.strip()
            and i + 1 < len(lines)
            and _RST_UNDERLINE.match(lines[i + 1].strip())
            and len(lines[i + 1].strip()) >= len(line.strip())
        ):
            heading = line.strip()
            i += 1
        if heading is not None:
            current = (plain_text(heading), i + 1, [])
            out.append(current)
        elif current is not None:
            current[2].append(line)
        i += 1
    return out


def section_command_text(body: list[str], limit: int = 800) -> str | None:
    """The first code block of a section, else its first paragraph."""
    in_fence = False
    code: list[str] = []
    for line in body:
        if line.strip().startswith(("```", "~~~")):
            if in_fence:
                break
            in_fence = True
            continue
        if in_fence:
            code.append(line)
    text = "\n".join(code).strip()
    if not text:
        para: list[str] = []
        for line in body:
            if not line.strip():
                if para:
                    break
                continue
            para.append(line.strip())
        text = plain_text(" ".join(para))
    return text[:limit] if text else None


# -- data loading ------------------------------------------------------------------------------
@dataclass
class ConfigFact:
    path: str
    kind: str
    data: dict[str, Any]


def config_facts(conn: sqlite3.Connection) -> list[ConfigFact]:
    out: list[ConfigFact] = []
    rows = conn.execute(
        "SELECT f.path, ff.facts_json FROM file_facts ff JOIN files f ON f.id = ff.file_id "
        "WHERE f.is_secret_like = 0 AND ff.facts_json LIKE '%\"config\":{%' ORDER BY f.path"
    )
    for path, raw in rows:
        try:
            config = json.loads(raw).get("config")
        except (ValueError, AttributeError):
            continue
        if isinstance(config, dict) and config.get("kind"):
            out.append(ConfigFact(path, str(config["kind"]), config))
    return out


def _first_existing(conn: sqlite3.Connection, names: tuple[str, ...]) -> str | None:
    for name in names:
        row = conn.execute(
            "SELECT path FROM files WHERE path = ? AND is_secret_like = 0", (name,)
        ).fetchone()
        if row:
            return str(row[0])
    return None


def _line_with(text: str, needle: str) -> int | None:
    for i, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            return i
    return None


# -- sections ----------------------------------------------------------------------------------
def languages(conn: sqlite3.Connection) -> list[LanguageBreakdown]:
    rows = conn.execute(
        "SELECT language, tier, COUNT(*), SUM(loc), SUM(size) FROM files "
        "WHERE language IS NOT NULL AND is_generated = 0 GROUP BY language, tier"
    ).fetchall()
    total = sum(int(r[3] or 0) for r in rows) or 1
    merged: dict[str, list[Any]] = {}
    for lang, tier, files, loc, size in rows:
        cur = merged.setdefault(lang, [tier, 0, 0, 0])
        cur[1] += files
        cur[2] += int(loc or 0)
        cur[3] += int(size or 0)
        if tier == "deep" or (tier == "standard" and cur[0] == "basic"):
            cur[0] = tier
    return sorted(
        (
            LanguageBreakdown(
                language=lang,
                tier=tier,
                files=files,
                loc=loc,
                bytes=size,
                share=round(loc / total, 4),
            )
            for lang, (tier, files, loc, size) in merged.items()
        ),
        key=lambda b: (-b.loc, b.language),
    )


def structure(paths: list[str]) -> list[StructureEntry]:
    """Top two directory levels with file counts; root files listed as files."""
    top_dirs: dict[str, Counter[str]] = defaultdict(Counter)
    top_counts: Counter[str] = Counter()
    root_files: list[str] = []
    second_files: dict[str, list[str]] = defaultdict(list)
    for p in paths:
        parts = p.split("/")
        if len(parts) == 1:
            root_files.append(p)
            continue
        top_counts[parts[0]] += 1
        if len(parts) == 2:
            second_files[parts[0]].append(p)
        else:
            top_dirs[parts[0]][f"{parts[0]}/{parts[1]}"] += 1
    out: list[StructureEntry] = []
    for d in sorted(top_counts):
        children = [
            StructureEntry(path=c, kind="dir", files=n, children=[])
            for c, n in sorted(top_dirs[d].items())
        ]
        children += [
            StructureEntry(path=f, kind="file", files=1, children=[])
            for f in sorted(second_files[d])
        ]
        out.append(
            StructureEntry(
                path=d,
                kind="dir",
                files=top_counts[d],
                children=children[:MAX_STRUCTURE_CHILDREN],
            )
        )
    out += [StructureEntry(path=f, kind="file", files=1, children=[]) for f in sorted(root_files)]
    return out


def frameworks(
    graph: RepoGraph, configs: list[ConfigFact], manifest_text: dict[str, str]
) -> list[Framework]:
    found: dict[str, Framework] = {}

    def add(name: str, category: str, spec: str | None, ev: Evidence) -> None:
        cur = found.get(name)
        if cur is None:
            found[name] = Framework(name=name, category=category, version_spec=spec, evidence=[ev])
        else:
            if cur.version_spec is None and spec:
                cur.version_spec = spec
            if len(cur.evidence) < 3 and ev not in cur.evidence:
                cur.evidence.append(ev)

    for cf in configs:
        deps = cf.data.get("dependencies")
        if not isinstance(deps, dict):
            continue
        text = manifest_text.get(cf.path, "")
        for dep, spec in sorted(deps.items()):
            hit = match_framework(str(dep))
            if hit:
                line = _line_with(text, str(dep)) if text else None
                add(hit[0], hit[1], str(spec) or None, Evidence(path=cf.path, line=line))
    for e in graph.edges:
        if e.type != "imports":
            continue
        target = graph.nodes.get(e.target)
        if target is None or target.kind != "external":
            continue
        hit = match_framework(target.label)
        if hit and hit[0] not in found:
            src = graph.nodes.get(e.origin)
            add(hit[0], hit[1], None, Evidence(path=(src.path if src else "") or "", line=e.line))
    for ep in graph.endpoints:
        name = ENDPOINT_FRAMEWORKS.get(ep.framework.lower(), ep.framework)
        add(name, "web", None, Evidence(path=ep.file_path, line=ep.line))
    return sorted(found.values(), key=lambda f: (f.category, f.name.lower()))


def external_dependencies(
    graph: RepoGraph, configs: list[ConfigFact], limit: int = 100
) -> list[ExternalDependency]:
    specs: dict[str, str] = {}
    scopes: dict[str, set[str]] = defaultdict(set)
    for cf in configs:
        deps = cf.data.get("dependencies")
        if isinstance(deps, dict):
            for k, v in deps.items():
                specs.setdefault(str(k).lower(), str(v))
        for name, declared in (cf.data.get("dependency_scopes") or {}).items():
            scopes[name.lower()].update(declared)
    importers: dict[str, set[str]] = defaultdict(set)
    evidence: dict[str, list[Evidence]] = defaultdict(list)
    for e in graph.edges:
        target = graph.nodes.get(e.target)
        if target is None or target.kind != "external" or e.type not in ("imports", "depends_on"):
            continue
        if e.type == "imports":
            importers[target.id].add(e.origin)
        if len(evidence[target.id]) < 3:
            src = graph.nodes.get(e.origin)
            ev = Evidence(path=(src.path if src else "") or "", line=e.line)
            if ev not in evidence[target.id]:
                evidence[target.id].append(ev)
    out = []
    for node in graph.nodes.values():
        if node.kind != "external" or (node.language or "") in NON_PACKAGE_ECOSYSTEMS:
            continue
        out.append(
            ExternalDependency(
                name=node.label,
                ecosystem=node.language or "unknown",
                category=integration_category(node.label),
                version_spec=specs.get(node.label.lower()) or None,
                importers=len(importers[node.id]),
                declaration_scopes=sorted(scopes[node.label.lower()]) or None,
                evidence=evidence[node.id],
            )
        )
    out.sort(key=lambda d: (-d.importers, d.name))
    return out[:limit]


def entry_points(graph: RepoGraph) -> list[EntryPoint]:
    files = {n.path for n in graph.nodes.values() if n.kind == "file"}
    out = []
    for e in graph.entry_points:
        kind = e.get("kind") if e.get("kind") in _ENTRY_KINDS else "other"
        path = str(e.get("path") or "")
        command = e.get("command")
        line = e.get("line") or None
        target = None
        if kind in ("python_main", "go_main", "jvm_main", "rust_main") and path in files:
            target = Evidence(path=path, line=line)
        elif kind in ("package_main", "package_bin", "rust_bin") and command:
            declared = posixpath.normpath(posixpath.join(posixpath.dirname(path), command))
            if declared in files:
                target = Evidence(path=declared)
        out.append(
            EntryPoint(
                kind=cast(EntryPointKind, kind),
                label=str(e.get("label") or e.get("path") or ""),
                command=command,
                evidence=Evidence(path=path, line=line),
                target=target,
            )
        )
    return out


def endpoints(graph: RepoGraph) -> list[EndpointInfo]:
    out = []
    for ep in graph.endpoints:
        handler = graph.nodes.get(ep.handler) if ep.handler else None
        out.append(
            EndpointInfo(
                id=ep.id,
                framework=ep.framework,
                method=ep.method,
                path=ep.path,
                handler=ep.handler if handler else None,
                handler_label=(handler.qualified_name or handler.label) if handler else None,
                evidence=Evidence(path=ep.file_path, line=ep.line),
            )
        )
    return out


def important_files(graph: RepoGraph, limit: int = 10) -> list[ImportantFile]:
    pr = graph.pagerank("file")
    entry = {e.target.path for e in entry_points(graph) if e.target is not None}
    entry_ids = {n.id for n in graph.nodes.values() if n.kind == "file" and n.path in entry}
    endpoint_counts = Counter(ep.file_node for ep in graph.endpoints)
    imports = graph.file_graph()
    files = [n for n in graph.nodes.values() if n.kind == "file" and not n.is_test]
    ranked = sorted(files, key=lambda n: (-pr.get(n.id, 0.0), n.path or ""))
    chosen: list[str] = [n.id for n in ranked[:limit]]
    for fid in sorted(entry_ids) + sorted(endpoint_counts):
        if fid not in chosen and len(chosen) < limit + 5:
            chosen.append(fid)
    rank_of = {n.id: i + 1 for i, n in enumerate(ranked)}
    out = []
    for fid in chosen:
        node = graph.nodes.get(fid)
        if node is None:
            continue
        reasons = []
        if rank_of.get(fid, limit + 1) <= limit:
            reasons.append(f"high PageRank (#{rank_of[fid]})")
        if fid in entry_ids:
            reasons.append("static entry-point candidate")
        if endpoint_counts.get(fid):
            n = endpoint_counts[fid]
            reasons.append(f"defines {n} endpoint{'s' if n != 1 else ''}")
        n = imports.in_degree(fid)
        if n:
            reasons.append(f"imported by {n} file{'s' if n != 1 else ''}")
        out.append(
            ImportantFile(
                path=node.path or fid,
                reasons=reasons or ["in the import graph"],
                pagerank=round(pr[fid], 6) if fid in pr else None,
            )
        )
    return out


def test_directories(paths: list[str]) -> list[str]:
    out: set[str] = set()
    for p in paths:
        parts = p.split("/")[:-1]
        for i, seg in enumerate(parts):
            if seg.lower() in TEST_DIR_NAMES:
                out.add("/".join(parts[: i + 1]))
                break
        else:
            if parts:
                out.add("/".join(parts))
    # Keep only the top-most directories.
    tops = sorted(out)
    return [d for d in tops if not any(d.startswith(o + "/") for o in tops if o != d)]


def build_instructions(
    readme_path: str | None,
    readme: str | None,
    configs: list[ConfigFact],
    makefile_path: str | None,
    makefile: str | None,
    manifest_text: dict[str, str],
) -> list[BuildInstruction]:
    out: list[BuildInstruction] = []
    if readme_path and readme:
        for heading, line, body in readme_sections(readme):
            if not BUILD_HEADINGS.search(heading):
                continue
            text = section_command_text(body)
            if text:
                out.append(
                    BuildInstruction(
                        source="readme",
                        title=heading[:200],
                        text=text,
                        evidence=Evidence(path=readme_path, line=line),
                    )
                )
            if len(out) >= 6:
                break
    for cf in configs:
        scripts = cf.data.get("scripts") if cf.kind == "package.json" else None
        if not isinstance(scripts, dict):
            continue
        text = manifest_text.get(cf.path, "")
        for name, command in list(scripts.items())[:15]:
            out.append(
                BuildInstruction(
                    source="manifest_script",
                    title=f"npm run {name}"[:200],
                    text=str(command)[:800],
                    evidence=Evidence(path=cf.path, line=_line_with(text, f'"{name}"')),
                )
            )
    if makefile_path and makefile:
        seen: set[str] = set()
        lines = makefile.splitlines()
        for i, mline in enumerate(lines, start=1):
            m = _MAKE_TARGET.match(mline)
            if not m or m.group(1) in seen or m.group(1).startswith("."):
                continue
            seen.add(m.group(1))
            recipe: list[str] = []
            for nxt in lines[i:]:
                if not nxt.startswith("\t"):
                    break
                recipe.append(nxt.strip())
            out.append(
                BuildInstruction(
                    source="makefile_target",
                    title=f"make {m.group(1)}",
                    text="\n".join(recipe)[:800] or mline.strip()[:800],
                    evidence=Evidence(path=makefile_path, line=i),
                )
            )
            if len(seen) >= 20:
                break
    return out


def starting_points(graph: RepoGraph, limit: int = 5) -> list[StartingPoint]:
    pr = graph.pagerank("file")
    out: list[StartingPoint] = []
    imports = graph.file_graph()
    files = {n.path: n for n in graph.nodes.values() if n.kind == "file" and n.path}
    targets = {e.target.path for e in entry_points(graph) if e.target is not None}
    targets.update(ep.file_path for ep in graph.endpoints)
    ranked_paths = sorted(
        files, key=lambda path: (path not in targets, -pr.get(files[path].id, 0.0), path)
    )
    for path in ranked_paths:
        n = files[path]
        if n.is_test:
            continue
        if path in targets:
            reason = "Static entry-point candidate"
        elif count := imports.in_degree(n.id):
            reason = f"Imported by {count} indexed file(s)"
        else:
            reason = "Indexed file to explore"
        out.append(StartingPoint(path=path, reason=reason))
        if len(out) >= limit:
            break
    return out[:limit]


def extract_overview(
    conn: sqlite3.Connection, graph: RepoGraph, repo: RepoRow, *, group_depth: int
) -> ExtractedOverview:
    graph = public_graph(conn, graph)
    paths = [
        r[0] for r in conn.execute("SELECT path FROM files WHERE is_secret_like = 0 ORDER BY path")
    ]
    test_paths = [
        r[0] for r in conn.execute("SELECT path FROM files WHERE is_test = 1 ORDER BY path")
    ]
    configs = config_facts(conn)
    changed: list[str] = []

    def indexed(path: str) -> str | None:
        row = conn.execute("SELECT sha256 FROM files WHERE path = ?", (path,)).fetchone()
        text = _read_indexed(repo, path, row[0]) if row else None
        if text is None:
            changed.append(path)
        return text

    manifest_text = {cf.path: text for cf in configs if (text := indexed(cf.path)) is not None}
    readme_path = _first_existing(conn, README_NAMES)
    readme = indexed(readme_path) if readme_path else None
    description = readme_paragraph(readme) if readme else None
    makefile_path = _first_existing(conn, MAKEFILE_NAMES)
    makefile = indexed(makefile_path) if makefile_path else None
    arch = architecture(graph, repo_id=repo.id, group_depth=group_depth)
    modules = sorted(arch.subsystems, key=lambda s: (-s.pagerank, s.name))[:10]
    return ExtractedOverview(
        description=description[0] if description else None,
        description_evidence=Evidence(
            path=readme_path, line=description[1], end_line=description[2]
        )
        if description and readme_path
        else None,
        languages=languages(conn),
        frameworks=frameworks(graph, configs, manifest_text),
        structure=structure(paths),
        major_modules=[
            ModuleRank(id=s.id, name=s.name, files=s.files, pagerank=s.pagerank, layer=s.layer)
            for s in modules
        ],
        important_files=important_files(graph),
        entry_points=entry_points(graph),
        endpoints=endpoints(graph),
        config_files=[
            r[0]
            for r in conn.execute(
                "SELECT path FROM files WHERE is_config = 1 AND is_secret_like = 0 "
                "ORDER BY path LIMIT 100"
            )
        ],
        external_dependencies=external_dependencies(graph, configs),
        test_directories=test_directories(test_paths),
        build_instructions=build_instructions(
            readme_path, readme, configs, makefile_path, makefile, manifest_text
        ),
        cycles=[
            CycleSummary(size=len(c), members=[graph.nodes[n].path or n for n in c])
            for c in graph.sccs("file")
        ],
        starting_points=starting_points(graph),
        changed_evidence_files=sorted(set(changed)) or None,
    )

"""Deterministic architecture inference (SPEC §7.4).

1. Files are grouped into subsystems by directory prefix (``group_depth`` levels); groups
   with fewer than :data:`MIN_GROUP_FILES` files merge into their parent directory.
2. Each subsystem gets a layer hint from its directory names (the evidence is reported).
3. Layers are ordered by condensation-DAG depth of the subsystem import graph; a lower
   layer importing a higher one is reported as an observation, not an error.
4. External integrations are externals grouped into known categories.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import cast

import networkx as nx

from codeatlas.graph.model import RepoGraph
from codeatlas.graph.views import Aggregate, bfs_order, node_model
from codeatlas.resolve.common import RANK
from codeatlas.server.models.common import Evidence
from codeatlas.server.models.graph import GraphResponse
from codeatlas.server.models.overview import (
    ArchitectureResponse,
    CycleSummary,
    IntegrationGroup,
    Layer,
    LayerName,
    LayerViolation,
    Subsystem,
)

MIN_GROUP_FILES = 3
LAYER_HINTS: dict[str, frozenset[str]] = {
    "interface": frozenset(
        {
            "api",
            "apis",
            "routes",
            "routers",
            "router",
            "controllers",
            "controller",
            "handlers",
            "handler",
            "views",
            "view",
            "endpoints",
            "cli",
            "commands",
            "pages",
            "server",
            "web",
            "ui",
            "components",
        }
    ),
    "domain": frozenset(
        {"services", "service", "usecases", "usecase", "domain", "core", "logic", "business"}
    ),
    "persistence": frozenset(
        {
            "models",
            "model",
            "repositories",
            "repository",
            "repo",
            "db",
            "database",
            "dao",
            "store",
            "stores",
            "storage",
            "migrations",
            "schema",
            "schemas",
            "entities",
        }
    ),
    "integration": frozenset(
        {
            "clients",
            "client",
            "integrations",
            "integration",
            "adapters",
            "adapter",
            "gateways",
            "gateway",
            "providers",
            "external",
        }
    ),
    "shared": frozenset(
        {
            "utils",
            "util",
            "common",
            "lib",
            "libs",
            "helpers",
            "helper",
            "shared",
            "pkg",
            "internal",
            "support",
            "types",
        }
    ),
    "tests": frozenset({"tests", "test", "__tests__", "spec", "specs", "e2e", "testing"}),
}
#: Canonical position, lowest first: a layer importing a layer with a higher rank is a
#: violation (e.g. persistence importing interface).
CANONICAL_RANK = {"shared": 0, "persistence": 1, "integration": 2, "domain": 3, "interface": 4}

INTEGRATION_CATEGORIES: dict[str, tuple[str, ...]] = {
    "db-driver": (
        "sqlalchemy",
        "psycopg",
        "psycopg2",
        "pymysql",
        "mysqlclient",
        "pymongo",
        "motor",
        "redis",
        "sqlite3",
        "asyncpg",
        "peewee",
        "django",
        "prisma",
        "@prisma/client",
        "pg",
        "mysql",
        "mysql2",
        "mongodb",
        "mongoose",
        "ioredis",
        "sequelize",
        "typeorm",
        "knex",
        "drizzle-orm",
        "gorm.io/gorm",
        "github.com/jackc/pgx",
        "github.com/lib/pq",
        "go.mongodb.org/mongo-driver",
        "github.com/redis/go-redis",
        "diesel",
        "sqlx",
        "rusqlite",
        "tokio-postgres",
        "mongodb",
        "redis-rs",
        "elasticsearch",
        "@elastic/elasticsearch",
    ),
    "http-client": (
        "requests",
        "httpx",
        "aiohttp",
        "urllib3",
        "urllib",
        "http.client",
        "axios",
        "node-fetch",
        "got",
        "undici",
        "superagent",
        "ky",
        "net/http",
        "github.com/go-resty/resty",
        "reqwest",
        "hyper",
        "okhttp",
        "retrofit",
    ),
    "cloud-sdk": (
        "boto3",
        "botocore",
        "google-cloud",
        "google",
        "azure",
        "firebase-admin",
        "@aws-sdk",
        "aws-sdk",
        "@google-cloud",
        "@azure",
        "firebase",
        "github.com/aws/aws-sdk-go",
        "github.com/aws/aws-sdk-go-v2",
        "cloud.google.com/go",
        "aws-sdk-s3",
        "aws-config",
    ),
    "queue": (
        "celery",
        "kombu",
        "pika",
        "kafka",
        "kafka-python",
        "confluent-kafka",
        "aiokafka",
        "rq",
        "dramatiq",
        "bullmq",
        "bull",
        "amqplib",
        "kafkajs",
        "nats",
        "github.com/segmentio/kafka-go",
        "github.com/rabbitmq/amqp091-go",
        "lapin",
        "rdkafka",
    ),
    "ai-sdk": (
        "openai",
        "anthropic",
        "google-generativeai",
        "google-genai",
        "groq",
        "@anthropic-ai/sdk",
        "langchain",
        "@google/genai",
        "@google/generative-ai",
    ),
    "messaging": (
        "twilio",
        "sendgrid",
        "@sendgrid/mail",
        "nodemailer",
        "slack-sdk",
        "@slack/web-api",
    ),
}


def integration_category(name: str) -> str | None:
    lowered = name.lower()
    for category, names in INTEGRATION_CATEGORIES.items():
        for n in names:
            if (
                lowered == n
                or lowered.startswith(n + "/")
                or lowered.startswith(n + "-")
                or lowered.startswith(n + ".")
            ):
                return category
    return None


@dataclass(slots=True)
class _Group:
    name: str
    files: list[str] = field(default_factory=list)  # file node ids


def _group_key(path: str, depth: int) -> str:
    parts = path.split("/")[:-1]
    return "/".join(parts[:depth]) or "."


def subsystems_of(graph: RepoGraph, depth: int) -> dict[str, str]:
    """file node id -> subsystem name (directory prefix)."""
    files = sorted(
        (n for n in graph.nodes.values() if n.kind == "file" and n.path), key=lambda n: n.path or ""
    )
    assign = {f.id: _group_key(f.path or "", depth) for f in files}
    # Merge tiny groups into their parent directory, deepest first.
    for _ in range(depth):
        sizes = Counter(assign.values())
        changed = False
        for fid, g in list(assign.items()):
            if g != "." and sizes[g] < MIN_GROUP_FILES:
                parent = g.rsplit("/", 1)[0] if "/" in g else "."
                assign[fid] = parent
                changed = True
        if not changed:
            break
    return assign


def layer_for(name: str, test_share: float) -> tuple[LayerName, str]:
    if test_share >= 0.5:
        return "tests", f"{round(test_share * 100)}% of its files are tests"
    for segment in reversed(name.split("/")):
        lowered = segment.lower()
        for layer, words in LAYER_HINTS.items():
            if lowered in words:
                return cast(LayerName, layer), f"directory name '{segment}'"
    return "other", "no layer hint in the directory names"


def architecture(graph: RepoGraph, *, repo_id: str, group_depth: int) -> ArchitectureResponse:
    assign = subsystems_of(graph, group_depth)
    groups: dict[str, list[str]] = defaultdict(list)
    for fid, g in assign.items():
        groups[g].append(fid)
    pr = graph.pagerank("file")
    sub_id = {g: f"subsystem:{g}" for g in groups}

    # Subsystem dependency graph from file imports.
    dep_counts: Counter[tuple[str, str]] = Counter()
    examples: dict[tuple[str, str], list[Evidence]] = defaultdict(list)
    for e in graph.edges:
        if e.type != "imports":
            continue
        a, b = assign.get(e.source), assign.get(e.target)
        if a is None or b is None or a == b:
            continue
        dep_counts[(a, b)] += 1
        if len(examples[(a, b)]) < 3:
            examples[(a, b)].append(Evidence(path=graph.nodes[e.source].path or "", line=e.line))
    sg: nx.DiGraph[str] = nx.DiGraph()
    sg.add_nodes_from(groups)
    sg.add_edges_from(dep_counts)
    cond = nx.condensation(sg)
    # depth = longest path from the component to a sink (things nothing else depends on).
    depth_of_comp: dict[int, int] = {}
    for comp in reversed(list(nx.topological_sort(cond))):
        succ = list(cond.successors(comp))
        depth_of_comp[comp] = 1 + max(depth_of_comp[s] for s in succ) if succ else 0
    mapping = cond.graph["mapping"]
    depth_of = {g: depth_of_comp[mapping[g]] for g in groups}

    subsystems: list[Subsystem] = []
    layer_of: dict[str, LayerName] = {}
    for g in sorted(groups):
        members = groups[g]
        tests = sum(1 for f in members if graph.nodes[f].is_test)
        layer, evidence = layer_for(g, tests / len(members))
        layer_of[g] = layer
        subsystems.append(
            Subsystem(
                id=sub_id[g],
                name=g,
                path=g,
                files=len(members),
                loc=sum(graph.nodes[f].loc for f in members),
                layer=layer,
                layer_evidence=evidence,
                pagerank=round(sum(pr.get(f, 0.0) for f in members), 6),
                depth=depth_of[g],
                depends_on=sorted(sub_id[b] for (a, b) in dep_counts if a == g),
            )
        )

    by_layer: dict[LayerName, list[str]] = defaultdict(list)
    for g, layer in layer_of.items():
        by_layer[layer].append(g)
    mean_depth = {layer: sum(depth_of[g] for g in gs) / len(gs) for layer, gs in by_layer.items()}
    ordered = sorted(
        by_layer,
        key=lambda layer: (
            layer == "tests",
            -mean_depth[layer],
            -CANONICAL_RANK.get(layer, -1),
            layer,
        ),
    )
    layers = [
        Layer(name=layer, order=i, subsystems=sorted(sub_id[g] for g in by_layer[layer]))
        for i, layer in enumerate(ordered)
    ]

    violations = []
    for (a, b), count in sorted(dep_counts.items()):
        la, lb = layer_of[a], layer_of[b]
        if (
            la in CANONICAL_RANK
            and lb in CANONICAL_RANK
            and CANONICAL_RANK[la] < CANONICAL_RANK[lb]
        ):
            violations.append(
                LayerViolation(
                    source=sub_id[a],
                    target=sub_id[b],
                    source_layer=la,
                    target_layer=lb,
                    edge_count=count,
                    examples=examples[(a, b)],
                )
            )

    integrations: dict[str, tuple[set[str], set[str]]] = {}
    for e in graph.edges:
        n = graph.nodes.get(e.target)
        if n is None or n.kind != "external" or e.type not in ("imports", "depends_on"):
            continue
        category = integration_category(n.label)
        if category is None:
            continue
        names, users = integrations.setdefault(category, (set(), set()))
        names.add(n.label)
        src = graph.nodes[e.source]
        owner = src.id if src.kind == "file" else src.file_node
        if owner is not None and owner in assign and e.type == "imports":
            users.add(sub_id[assign[owner]])
    integration_groups = [
        IntegrationGroup(category=c, externals=sorted(n), used_by=sorted(u))
        for c, (n, u) in sorted(integrations.items())
    ]

    cycles = [
        CycleSummary(size=len(c), members=[graph.nodes[n].path or n for n in c])
        for c in graph.sccs("file")
    ]
    return ArchitectureResponse(
        repo_id=repo_id,
        commit=graph.commit,
        group_depth=group_depth,
        subsystems=subsystems,
        layers=layers,
        violations=violations,
        integrations=integration_groups,
        cycles=cycles,
        ai_status="not_requested",
        ai_error=None,
        ai=None,
    )


class UnknownFocusError(LookupError):
    """The architecture focus names no subsystem or layer of this grouping."""


def architecture_graph(
    graph: RepoGraph,
    arch: ArchitectureResponse,
    *,
    min_confidence: str,
    max_nodes: int,
    focus: str | None = None,
    depth: int = 1,
    direction: str = "both",
) -> GraphResponse:
    """The ``architecture`` graph view: layers as compound parents of subsystems.

    With ``focus`` (``subsystem:<name>`` or ``layer:<name>``) only the focused subsystems
    and those within ``depth`` hops over subsystem imports (``direction`` in/out/both) are
    returned, with their layers as parents. A focus outside this grouping raises
    :class:`UnknownFocusError`.
    """
    layer_node = {s.id: f"layer:{s.layer}" for s in arch.subsystems}
    assign = subsystems_of(graph, arch.group_depth)
    floor = RANK[min_confidence]
    aggs: dict[tuple[str, str, str], Aggregate] = {}
    for e in graph.edges:
        if e.type != "imports" or RANK[e.confidence] < floor:
            continue
        a, b = assign.get(e.source), assign.get(e.target)
        if a is None or b is None or a == b:
            continue
        key = (f"subsystem:{a}", f"subsystem:{b}", "imports")
        agg = aggs.get(key) or aggs.setdefault(key, Aggregate(key[0], key[1], "imports"))
        agg.add(e.confidence, None)

    subs = sorted(arch.subsystems, key=lambda s: (-s.pagerank, s.id))
    if focus is not None:
        if focus.startswith("layer:"):
            seeds = [s.id for s in subs if layer_node[s.id] == focus]
        else:
            seeds = [s.id for s in subs if s.id == focus]
        if not seeds:
            raise UnknownFocusError(focus)
        adj_out: dict[str, set[str]] = defaultdict(set)
        adj_in: dict[str, set[str]] = defaultdict(set)
        for src, dst, _ in aggs:
            adj_out[src].add(dst)
            adj_in[dst].add(src)
        reach: dict[str, int] = {}
        for seed in seeds:
            for n in bfs_order(adj_out, adj_in, seed, depth, direction):
                reach.setdefault(n, len(reach))
        # Seeds first, then by BFS discovery order, so truncation keeps the focus.
        subs = sorted((s for s in subs if s.id in reach), key=lambda s: reach[s.id])
    used_layers = {layer_node[s.id] for s in subs}
    layer_ids = [
        f"layer:{layer.name}" for layer in arch.layers if f"layer:{layer.name}" in used_layers
    ]
    keep_subs = subs[: max(0, max_nodes - len(layer_ids))]
    keep = {s.id for s in keep_subs}
    kept_layers = {layer_node[s.id] for s in keep_subs}
    layer_ids = [lid for lid in layer_ids if lid in kept_layers or focus is None]
    nodes = [node_model(graph, lid, label=lid.split(":", 1)[1]) for lid in layer_ids]
    nodes += [node_model(graph, s.id, parent=layer_node[s.id], label=s.name) for s in keep_subs]
    candidates = {s.id for s in subs}
    edges = [a.model() for k, a in sorted(aggs.items()) if a.source in keep and a.target in keep]
    return GraphResponse(
        view="architecture",
        focus=focus,
        depth=depth if focus is not None else 1,
        nodes=nodes,
        edges=edges,
        truncated=len(keep_subs) < len(subs),
        total_nodes=len(subs) + len(used_layers),
        total_edges=sum(
            1 for a in aggs.values() if a.source in candidates and a.target in candidates
        ),
        commit=graph.commit,
    )

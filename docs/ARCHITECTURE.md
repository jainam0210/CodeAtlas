# Architecture

CodeAtlas is one Python process that serves a JSON API and a React app on the loopback interface. It reads a repository, stores what it finds in SQLite, and answers every page from that index. It never runs, installs or builds the code it reads.

This page describes how the parts fit together. Why they are this way is in [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md), and the ideas behind them are explained in [LEARNING_GUIDE.md](LEARNING_GUIDE.md).

## Components

```mermaid
flowchart LR
  subgraph user["Your machine"]
    UI["React app<br/>frontend/"]
    CLI["CLI<br/>codeatlas/cli.py"]
    subgraph proc["CodeAtlas process"]
      API["FastAPI server<br/>server/"]
      JOBS["Job manager<br/>indexing/jobs.py"]
      PIPE["Pipeline<br/>indexing/pipeline.py"]
      READ["Graph · search · overview<br/>learning · export"]
      AI["AI layer<br/>ai/"]
    end
    WORK["Parse workers<br/>parsing/worker.py"]
    GIT["git, sandboxed<br/>gitinfo/runner.py"]
    DB[("app.db<br/>index.db per repository")]
    REPO[/"Repository files<br/>read only"/]
    MODEL["Local embedding model"]
  end
  REMOTE["Git host"]
  LLM["Gemini or Groq<br/>only with consent"]

  UI -->|"HTTP + SSE"| API
  CLI --> PIPE
  API --> JOBS --> PIPE
  API --> READ --> DB
  API --> AI
  PIPE --> WORK
  PIPE --> GIT
  PIPE --> MODEL
  PIPE --> DB
  PIPE --> REPO
  GIT --> REPO
  GIT -->|"clone, fetch"| REMOTE
  AI --> READ
  AI -->|"redacted excerpts"| LLM
```

| Package | Responsibility | Start reading at |
| --- | --- | --- |
| `codeatlas/ingest/` | Source URLs and paths, file discovery, language and secret classification, safe reads | `discovery.py`, `safety.py` |
| `codeatlas/gitinfo/` | The only code that starts Git; history and co-change | `runner.py`, `history.py` |
| `codeatlas/parsing/` | Files to facts, in worker processes | `facts.py`, `worker.py` |
| `codeatlas/resolve/` | Facts to edges with a confidence | `context.py`, `registry.py` |
| `codeatlas/indexing/` | Pipeline, chunking, job queue, locks | `pipeline.py`, `jobs.py` |
| `codeatlas/store/` | SQLite connections and migrations | `migrations/` |
| `codeatlas/graph/` | Graph, centrality, impact, call paths, architecture | `model.py`, `impact.py` |
| `codeatlas/search/` | Keyword, symbol, semantic and fused search | `service.py` |
| `codeatlas/ai/` | Consent, context, providers, citation validation | `qa.py`, `client.py` |
| `codeatlas/overview/`, `learning/`, `export/` | Pages and exports derived from the index | `facts.py`, `path.py`, `builders.py` |
| `codeatlas/server/` | Routes, API models, session and Host checks | `app.py`, `security.py` |
| `frontend/src/` | The web app | `App.tsx`, `features/` |

## Data flow

1. **Import.** The server or CLI validates the source, registers the repository in `app.db` and queues a job. A URL is cloned into the repository's data directory; a local path is read in place.
2. **Index.** The pipeline fills the repository's `index.db` and raises its `index_revision`.
3. **Read.** Overview, graphs, search, learning and exports are computed from `index.db`. Graphs and vectors are cached in memory under the index generation and revision.
4. **Ask.** With a provider and consent, a question retrieves chunks, sends redacted excerpts and validates the answer's citations against them.

## Indexing pipeline

`Indexer.run` in `codeatlas/indexing/pipeline.py`:

```mermaid
flowchart TB
  D["discover<br/>list files, ignore rules, limits"] --> H["classify<br/>compare hashes, find renames"]
  H --> P["parse<br/>changed files, worker processes"]
  P --> G["git<br/>history, co-change"]
  G --> T
  subgraph T["one BEGIN IMMEDIATE transaction"]
    direction TB
    I["invalidate changed and deleted files"] --> F["store facts"]
    F --> R["resolve<br/>changed and dependent files"]
    R --> A["analyze<br/>tests, routes, endpoints"]
    A --> C["chunk + full-text index"]
    C --> V["publish index_revision"]
  end
  T --> OK(["repository is ready"])
  OK --> E["embed<br/>missing vectors, one commit per batch"]
```

- **Reading comes before writing.** Nothing is changed until all files are parsed and Git has answered, so a failed or killed run leaves the old index intact.
- **Parsing is isolated.** Workers are separate processes. The parent kills one that exceeds the time limit and starts another, so a bad file costs one file.
- **One job at a time.** A file lock in `$CODEATLAS_HOME` is shared by the server and the CLI.
- **Progress** is written to the job's row. The event stream polls that row, so a reconnecting browser misses nothing.

### Incremental refresh

A refresh parses only files whose content hash changed. The hard part is knowing which *unchanged* files must be resolved again. Every lookup a resolver makes into repository-wide state is stored as a key in `resolve_deps`. A file is resolved again if it:

- changed, or
- recorded a key that a changed file used to provide or now provides, or
- has edges into a changed file, or
- has an unresolved name.

The invariant is that a refreshed index equals a full rebuild. `tests/test_incremental.py` checks it after random sequences of edits, deletions, renames and moves.

## Facts, symbols and edges

- **Facts** are what one file says on its own: definitions, imports, calls, bases. Parsers know nothing about other files.
- **Resolution** turns facts into edges. One resolver handles each language family; `resolve/registry.py` is the list, and the language matrix in the API and README is generated from it.
- **Edges** have a type, an origin line and a confidence:
  - `confirmed`: scopes and imports lead to a single definition
  - `inferred`: a heuristic, such as the only method of that name
  - `unresolved`: the code does not settle it; the reason and candidates are kept

Edges describe source text. They are not observations of a running program.

## Graph

`RepoGraph` in `codeatlas/graph/model.py` loads nodes and edges into NetworkX once per revision. On it are built:

- **Dependency and call graphs**, limited to 300 nodes by default and 2,000 at most.
- **Metrics:** PageRank, betweenness (sampled above 2,000 nodes) and import cycles.
- **Impact:** a breadth-first walk over reversed edges, scored by confidence, distance and edge type.
- **Architecture:** directory-based subsystems, layer hints from directory names, and observations where a lower layer imports a higher one.

## Search

| Mode | Uses |
| --- | --- |
| `keyword` | FTS5 bm25 over text, path and identifiers |
| `symbol` | Exact, prefix, trigram and subsequence matches of names |
| `semantic` (default) | Exact cosine similarity of chunk embeddings |
| `hybrid` | Reciprocal rank fusion of the three |
| `hybrid_graph` | `hybrid` plus import and call neighbours of the top results. Used by Ask |

A chunk is usually one symbol. Text outside symbols, and files without any, are cut into overlapping windows. While vectors are missing, search falls back to keywords and says so.

## AI layer

```mermaid
sequenceDiagram
  participant U as Browser
  participant S as server/routers/ai.py
  participant Q as ai/qa.py
  participant P as Provider
  U->>S: question
  S->>Q: check provider and consent
  Q->>Q: retrieve chunks (hybrid_graph)
  Q->>Q: redact, number lines, fit the token budget
  Q-->>U: event: context
  Q->>P: excerpts + question (consent checked again)
  P-->>Q: streamed JSON
  Q-->>U: event: delta
  Q->>Q: validate every citation
  Q-->>U: event: final
```

- AI is off until a provider is chosen. Consent is stored per repository and provider and is checked each time data is sent.
- Excerpts are marked as untrusted data in the prompt, and answers are validated and rendered as inert text.
- Validated answers are cached under a hash of the model, prompt version, question and evidence.
- Every request is counted in `ai_usage`.

Validation shows that a citation points at text the model was given. It does not show that the claim is true, or that the source is the right kind: see the [documentation-citation finding](BENCHMARK_RESULTS.md#finding-valid-citations-to-the-wrong-kind-of-source).

## Storage

Everything is under `$CODEATLAS_HOME` (default `~/.local/share/codeatlas`): `app.db`, `models/`, `index.lock`, and `repos/<id>/` with `index.db`, vector files and, for URL imports, the clone.

```mermaid
erDiagram
  repos ||--o{ index_runs : "has jobs"
  repos ||--o{ repo_consents : "per provider"
  repos ||--o{ ai_usage : "requests"
  files ||--o| file_facts : "parser output"
  files ||--o{ symbols : defines
  files ||--o{ chunks : "cut into"
  files ||--o{ edges : "origin of"
  files ||--o{ endpoints : declares
  files ||--o{ resolve_deps : "looked up"
  symbols ||--o{ symbols : "parent of"
  chunks }o--o| embeddings : "by content hash"
  git_commits ||--o{ git_file_changes : contains
```

| Database | Tables |
| --- | --- |
| `app.db` | `repos`, `index_runs`, `settings`, `ai_usage`, `repo_consents` |
| `index.db`, source | `meta`, `files`, `file_facts`, `symbols`, `externals`, `edges`, `endpoints`, `resolve_deps` |
| `index.db`, search | `chunks`, `chunks_fts`, `symbols_fts`, `embeddings` |
| `index.db`, history | `git_commits`, `git_file_changes`, `cochange` |
| `index.db`, user and AI | `ai_cache`, `saved_answers`, `learning_progress` |

Migrations are numbered SQL files in `codeatlas/store/migrations/` and are never edited after release. Databases use WAL mode, so readers keep working during a refresh.

## Security boundaries

| Boundary | Threat | Control |
| --- | --- | --- |
| Repository → process | Hooks, build scripts, config that runs programs | Nothing is executed. Git runs with hooks, filters, pagers, signature programs and other config-driven commands disabled |
| Repository → file system | Symlinks, `..`, replaced directories | `RootReader` opens each path component with `O_NOFOLLOW` |
| Repository → resources | Huge files, deep nesting, huge history | Limits on files, bytes, clone size, Git output and parse time |
| Repository → browser | HTML or script in source and Markdown | Rendered as text or sanitized; `nosniff` on every response |
| Repository → model | Instructions hidden in source | Delimited as untrusted data; citations validated; images and unsafe links removed |
| Web page → local API | Cross-site requests, DNS rebinding | Loopback only, Host validation, no CORS, session cookie plus a per-origin proof |
| Process → provider | Secrets, unwanted uploads | Opt-in provider, consent per repository, secret files excluded, text redacted |
| Keys | Leaks | Read from the environment or OS keyring; never stored, logged or returned |

Redaction works on patterns, so an unusual secret in an ordinary source file can be missed. Do not grant consent for a repository whose code must not leave the machine.

## Contracts

The API models, routes, migrations and generated TypeScript types are frozen at the tag `contracts-v1`; changes since then only add. `make api` regenerates `frontend/src/api/`, and `make check` fails if it differs from the backend.

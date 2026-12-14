# CodeAtlas — Implementation Specification

Version 1.0 · 2026-12-13 · Source of truth for all coding agents. If this file and any prompt disagree, this file wins; if this file is ambiguous, choose the simplest correct option and record it in `docs/DESIGN_DECISIONS.md`.

---

## §1 Product and non-negotiables

CodeAtlas is a local-first, read-only codebase understanding platform. A user imports a Git repository (URL or local path) and gets: an overview, a source browser, symbol index, dependency/call/architecture graphs, keyword/symbol/semantic/hybrid search, source-grounded AI Q&A with clickable citations, change-impact analysis, Git history insights, incremental re-indexing, a structured learning path, interview preparation, and Markdown/JSON export.

Non-negotiables:

1. **Never execute repository content.** No installs, no build scripts, no hooks, no language servers or tools that run build scripts (e.g. no rust-analyzer, no `cargo`, no `npm install`, no `pip install` of the target).
2. **No placeholder features.** Every feature in §20 must work end to end. If something is partial, the UI and docs say exactly what is partial.
3. **No fabricated numbers.** Benchmarks and evaluation numbers come only from executed scripts, with raw outputs committed.
4. **Honest confidence.** Every relationship edge carries `confirmed`, `inferred` or `unresolved`. The UI never presents an inferred edge or a static call path as a verified runtime fact.
5. **Deterministic features work without any AI key**: browsing, symbols, graphs, keyword/symbol search, local semantic search, impact, git, deterministic overview, deterministic learning order and graph-derived quizzes, export.
6. **Repository text is untrusted** everywhere: rendering, AI prompts, file paths, git config.

## §2 Approved decisions

| ID | Decision |
|---|---|
| D1 | Local web app: FastAPI on 127.0.0.1 serves the built React SPA. Single command `codeatlas serve`. |
| D2 | Language tiers — Deep: Python, TypeScript, JavaScript (incl. TSX/JSX). Standard: Go, Java, Rust, C, C++, Kotlin. Basic: all other text files (incl. SQL, Markdown, YAML, TOML, shell). |
| D3 | Default embeddings: local `fastembed` with `jinaai/jina-embeddings-v2-base-code` (fallback `BAAI/bge-small-en-v1.5` if download/RAM is a problem). Optional Gemini `gemini-embedding-2`. |
| D4 | LLM providers: Gemini (primary, free tier Flash models), Groq (secondary, OpenAI-compatible), Mock (tests). Model IDs live in settings, never hard-coded in logic. |
| D5 | Private repos only via existing local clones or the user's own git credential helper. CodeAtlas never stores or requests tokens. |
| D6 | Codespace/`*.github.dev`/`*.app.github.dev` URLs are detected and explained; supported paths are (a) import the underlying repo URL/branch, (b) run CodeAtlas inside the Codespace and import the local path. |
| D7 | No licence file for now (owner's choice). Do not add LICENSE or licence headers. The README states "License: not yet chosen". The owner may add one before publishing. |

## §3 Repository layout

```
codeatlas/                  # Python package (backend)
  cli.py                    # Typer CLI
  config.py                 # settings (pydantic-settings), limits, paths
  server/                   # FastAPI app, routers, SSE, auth middleware
  store/                    # SQLite connection, migrations, repositories (DAO)
  ingest/                   # clone, local import, discovery, ignore rules, language detection, security
  parsing/                  # tree-sitter adapters, queries/<lang>/*.scm, python_ast.py, facts model
  resolve/                  # per-language resolvers, module maps, edge confidence
  graph/                    # NetworkX build, views, impact, centrality, SCC, layers, endpoints
  gitinfo/                  # sandboxed git runner, history, hotspots, co-change
  indexing/                 # pipeline orchestration, incremental diff, jobs, progress
  search/                   # FTS, symbol search, chunking, embeddings, vector index, hybrid ranking
  ai/                       # providers, context builder, prompts, citation validator, cache, usage, redaction
  overview/                 # deterministic facts, manifests, frameworks, AI interpretation
  learning/                 # learning path, quizzes, interview bank, progress
  export/                   # markdown/json exporters
frontend/                   # Vite + React + TS
e2e/                        # Playwright tests
tests/                      # pytest (unit + integration), tests/fixtures/ (small repos for unit tests)
evals/                      # fixture repos with expected.json, retrieval sets, runners
benchmarks/                 # indexing benchmarks, results/
examples/                   # sample exports from real repos
scripts/                    # openapi export, type generation, helper scripts
docs/                       # ARCHITECTURE, DESIGN_DECISIONS, LEARNING_GUIDE, INTERVIEW_GUIDE, BENCHMARK_RESULTS
.github/workflows/ci.yml
README.md AGENTS.md CLAUDE.md SPEC.md Makefile pyproject.toml
```

Data directory: `~/.local/share/codeatlas/` (override `CODEATLAS_HOME`). `app.db` = repo registry + settings + AI usage. `repos/<repo_id>/index.db` = per-repo index. `repos/<repo_id>/src/` = clone (URL imports only; local imports are read in place).

## §4 Data model (SQLite, WAL, foreign keys on)

`app.db`:
- `repos(id TEXT PK, name, source_kind['url','local'], source TEXT, local_path, default_branch, head_commit, status['new','indexing','ready','error'], error, ai_consent BOOL DEFAULT 0, created_at, updated_at, stats_json)`
- `index_runs(id PK, repo_id, kind['full','incremental'], started_at, finished_at, status, commit, files_added, files_modified, files_deleted, files_renamed, duration_ms, peak_rss_mb, error)`
- `settings(key PK, value_json)` — never stores secrets; API keys come from env or OS keyring.
- `ai_usage(id PK, repo_id, provider, model, purpose, input_tokens, output_tokens, latency_ms, cached BOOL, status, created_at)`

`index.db` (per repo):
- `files(id PK, path UNIQUE, language, tier, size, sha256, loc, is_test, is_config, is_generated, is_secret_like, parse_status['ok','partial','error','skipped'], parse_error, index_run_id)`
- `file_facts(file_id PK, facts_json)` — raw extracted imports, exports, call sites, class bases, decorators. Lets resolution re-run without re-parsing.
- `symbols(id PK, file_id, name, qualified_name, kind['module','class','interface','struct','enum','trait','function','method','variable','constant','type','endpoint'], parent_id, start_line, start_col, end_line, end_col, signature, docstring, decorators_json, exported BOOL, content_hash)` — index on `(qualified_name)`, `(name)`, `(file_id)`.
- `externals(id PK, name, ecosystem)` — third-party packages/modules.
- `edges(id PK, type['imports','calls','inherits','implements','defines','references','depends_on','tests','routes_to'], src_kind['file','symbol','external'], src_id, dst_kind, dst_id NULLABLE, dst_name, confidence['confirmed','inferred','unresolved'], origin_file_id, line, meta_json)` — `origin_file_id` = file whose facts produced the edge (invalidation key). Index on `(src_kind,src_id)`, `(dst_kind,dst_id)`, `(origin_file_id)`, `(dst_name)`.
- `endpoints(id PK, framework, method, path, handler_symbol_id, file_id, line)`
- `chunks(id PK, file_id, symbol_id NULLABLE, start_line, end_line, content_hash, text)`
- `embeddings(content_hash, model, dim, vector BLOB, PRIMARY KEY(content_hash, model))` — keyed by content, so unchanged code never re-embeds.
- FTS5: `chunks_fts(text, path, identifiers)` (unicode61, `identifiers` = camelCase/snake_case split tokens), `symbols_fts(name, qualified_name, docstring)` with `trigram` tokenizer for substring match.
- `git_commits(sha PK, author_hash, committed_at, message_subject, files_changed)` — author stored as a hash + display name only if needed for UI; no productivity scoring.
- `git_file_changes(sha, path, added, deleted, change_type, old_path)`
- `cochange(path_a, path_b, support, confidence_ab, confidence_ba)`
- `ai_cache(key PK, response_json, created_at)`
- `saved_answers(id PK, question, answer_json, created_at)`
- `learning_progress(item_id PK, kind['stage','quiz','exercise','interview'], status, score, updated_at)`
- `meta(key PK, value)` — schema version, indexed commit, embedding model, analytics timestamps.

Migrations: numbered SQL files, applied at startup.

## §5 Ingestion and security

### §5.1 Import sources
- **URL**: only `https://` URLs; host allowlist default `github.com`, `gitlab.com`, `bitbucket.org` (configurable). Normalize `.git` suffix, `/tree/<branch>` → branch. Reject `file://`, `ssh://`, `git://`, `ext::`.
- **Codespace URL** (`*.github.dev`, `*.app.github.dev`, `github.com/codespaces/...`): reject with an explanation and the two supported routes (D6).
- **Local path**: must exist, be a directory, be resolved with `realpath`; may or may not be a git repo. Read in place; never write into it.

### §5.2 Sandboxed git runner
All git calls go through one function: `subprocess.run([...], shell=False, timeout=...)` with env `GIT_TERMINAL_PROMPT=0`, `GIT_LFS_SKIP_SMUDGE=1`, `GIT_CONFIG_NOSYSTEM=1` only for clones, and always these flags:
```
git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c core.symlinks=false \
    -c protocol.file.allow=never -c protocol.ext.allow=never -c submodule.recurse=false \
    -c core.sshCommand=false -c diff.external= ...
```
Clone: `clone --filter=blob:none --no-recurse-submodules --single-branch [--branch B] -- <url> <dest>`; timeout 10 min; abort if `count-objects -v` size-pack > limit (default 1 GB). For local repos use only read commands (`rev-parse`, `log`, `ls-files`, `diff --name-status --no-ext-diff --no-textconv`); never `status` (fsmonitor) or `checkout`. Never log URLs containing credentials (strip userinfo).

### §5.3 Discovery
- Respect `.gitignore` (use `pathspec` with gitwildmatch; for git repos prefer `git ls-files -co --exclude-standard`).
- Built-in excludes: VCS dirs, `node_modules`, `vendor`, `dist`, `build`, `target`, `.venv`, `venv`, `__pycache__`, `.next`, `.cache`, coverage, lockfiles (indexed as config metadata only, not parsed), minified files (`*.min.*`, average line length > 300), generated markers (`@generated`, `DO NOT EDIT`), binaries (NUL byte in first 8 KB).
- Limits (config): max file size 1 MB, max files 20,000 indexed, max total text 200 MB. Exceeding limits marks files `skipped` with reason; never crashes.
- **Path safety**: every path is resolved and must stay under the repo root; symlinks are not followed (`os.walk(followlinks=False)`, `lstat`); symlinks are listed as metadata only. File content API rejects absolute paths, `..`, NUL bytes, and anything whose realpath leaves the root.
- Language detection by extension + shebang + filename (`Dockerfile`, `Makefile`), with tier from D2.
- Classify `is_test`, `is_config` (manifests, CI, Docker, env templates), `is_secret_like` (`.env*` except `.env.example`, `*.pem`, `*.key`, `id_rsa*`, `*credentials*`, `secrets.*`, `*.p12`, `.npmrc`, `.pypirc`).

### §5.4 Server security
- Bind 127.0.0.1 by default; `--host` requires `--i-understand-network-exposure`.
- Random session token generated at start, printed as `http://127.0.0.1:PORT/?token=...`; stored in an HttpOnly SameSite=Strict cookie; every `/api` call requires it.
- Validate `Host` header (DNS-rebinding protection). No CORS.
- Untrusted text is rendered as text; Markdown only through a sanitizer with raw HTML disabled; links get `rel="noopener noreferrer"` and only http(s).

## §6 Parsing and symbol extraction

### §6.1 Engine
- `tree-sitter` + `tree-sitter-language-pack` for all Deep and Standard languages. Per-language query files in `codeatlas/parsing/queries/<lang>/`: `symbols.scm`, `imports.scm`, `calls.scm`, `inheritance.scm`.
- Python additionally uses `ast` for precise scopes, decorators and signatures; if `ast` fails (syntax error), fall back to tree-sitter output and mark `parse_status='partial'`.
- Parsing runs in a `ProcessPoolExecutor(max_workers=max(1, cpu_count-1))`, bounded queue, per-file timeout 10 s. Workers return plain dataclasses (facts), never DB handles.

### §6.2 Extracted facts per file
Symbols (name, qualified name, kind, parent, span, signature, docstring/leading comment, decorators/annotations, exported), imports (module specifier, imported names, aliases, line), exports/re-exports, call sites (callee expression text, receiver kind: bare name / `self|this` / module alias / other object, enclosing symbol, line), class bases/implemented interfaces, endpoint declarations (§7.5).

### §6.3 Qualified names
`<module path>.<Outer>.<inner>` using language-appropriate module naming (Python dotted package path; TS/JS repo-relative path without extension; Go import path + name; Java/Kotlin package + class; Rust crate path; C/C++ `file::name`). Rust and C/C++ use the language-native `::` separator throughout (e.g. `fixture_rust::base::Base`); evaluation scorers treat `.` and `::` separators as equivalent when comparing qualified names. Duplicate names in different scopes must produce distinct qualified names; overloads (Java/C++/Kotlin) append `#<arity>`.

### §6.4 Resolvers and confidence
Edge confidence rules:
- `confirmed`: target found through scope/import resolution with a single candidate.
- `inferred`: heuristic (unique name match in the repo, receiver type guessed from a local constructor assignment, name match within imported/included files).
- `unresolved`: no target or multiple candidates; store `dst_name` and reason in `meta_json`. Builtins/stdlib calls are recorded as edges to `externals` (ecosystem `stdlib`) only for imports, not for every call.

Per language:
- **Python (Deep)**: module map from package roots (detect `src/` layout, `pyproject` packages, directories with `__init__.py` and namespace packages); absolute and relative imports, `import a.b as c`, `from x import y as z`, `from x import *` (via `__all__` if literal, else all public names → inferred); calls via local defs, imported names, module aliases (`mod.f()`), `self.m()`/`cls.m()` resolved through class + resolved bases (MRO over resolved bases), `super().m()`, `ClassName()` constructor → `__init__`; `obj.m()` where `obj = ClassName(...)` in the same function → inferred. Dynamic (`getattr`, `importlib`, `eval`) → unresolved with reason.
- **TypeScript/JavaScript (Deep)**: relative specifiers with extension probing (`.ts .tsx .d.ts .js .jsx .mjs .cjs` and `/index.*`), `tsconfig.json`/`jsconfig.json` `baseUrl` + `paths` (parse JSONC), `package.json` workspaces mapping local package names, ESM + CommonJS `require`, default/named/namespace imports, `export * from`, `export {a as b} from`; calls via imported bindings, local functions, `this.m()` within class (incl. resolved `extends`), `new X()`. Bare specifiers → externals.
- **Go (Standard)**: `go.mod` module path; import path → package directory; `pkg.Func()` with a known import alias → confirmed if exactly one definition; method calls on values → inferred by method name within the package and imported packages.
- **Java/Kotlin (Standard)**: package declaration + imports (single-type, wildcard) → files; same-package resolution; `extends`/`implements`; an unqualified call to a method of the enclosing class (or its resolved superclasses) with exactly one candidate is `confirmed`, per the general rule; other calls → inferred by method name on imported/same-package classes.
- **Rust (Standard)**: `mod x;` → `x.rs` / `x/mod.rs`; `use crate::/self::/super::` paths; external crates from `Cargo.toml` (parsed as TOML only); calls → inferred.
- **C/C++ (Standard)**: `#include "x.h"` resolved relative to the file then common include dirs (`include/`, `src/`, repo root); `<...>` → external; calls → inferred among included files.
- **Basic tier**: no symbols/edges; still browsable, chunked, keyword- and semantically searchable, and usable as AI context.

`tests` edges: a test file → files it imports, plus naming conventions (`test_x.py`→`x.py`, `x.test.ts`→`x.ts`, `x_test.go`→`x.go`, `XTest.java`→`X.java`) marked inferred.

## §7 Graph analysis

### §7.1 Construction
Load edges into a NetworkX `MultiDiGraph` per index run (cached in memory, invalidated on refresh). Views:
- **file**: files + externals, edges aggregated (`imports`, `depends_on`, `tests`) with counts and best confidence.
- **symbol**: symbols with `calls`, `inherits`, `implements`, `defines`, `references`.
- **package**: directories/packages as compound nodes (Cytoscape parents), edge counts between groups.
- **architecture**: §7.4.

### §7.2 Scoped subgraph API
`focus` node + `depth` (default 1, max 4) + direction (in/out/both) + node/edge type filters + `min_confidence` + `max_nodes` (default 300, hard max 2,000). Response includes `truncated: true` and counts when limited. Without a focus, return top nodes by PageRank up to `max_nodes`.

### §7.3 Metrics
PageRank (file and symbol graphs), betweenness (exact under 2,000 nodes, sampled `k=200` above), in/out degree, SCCs (cycles) with members, condensation DAG depth.

### §7.4 Architecture inference (deterministic first)
1. Group files into subsystems by top-level package/directory (configurable depth), merging tiny groups.
2. Layer hints from names and imports: `api|routes|controllers|handlers|views` → interface; `services|usecases|domain|core` → domain; `models|repositories|db|dao|store|migrations` → persistence; `clients|integrations|adapters|gateways` → integration; `utils|common|lib|helpers` → shared; tests separate.
3. Order layers by condensation-DAG depth; report layer violations (lower layer importing higher) as observations.
4. External integrations = externals grouped by known categories (DB drivers, HTTP clients, cloud SDKs, queues).
5. AI interpretation (optional) is shown in a separate, labelled panel with citations and the words "inferred interpretation".

### §7.5 Endpoints and entry points
Detect: Python decorators (`@app.get/post/...`, `@router.*`, `@app.route`, `@blueprint.route`, Django `path()/re_path()` in `urls.py`), Express/Koa/Fastify/Next.js route files, Go `http.HandleFunc`/`mux.HandleFunc`/gin/echo/chi `GET|POST`, Spring `@GetMapping|@PostMapping|@RequestMapping`. Entry points: `if __name__ == "__main__"`, `[project.scripts]`, `package.json` `bin`/`main`/`scripts.start`, Go `package main` + `func main`, Java/Kotlin `main`, Rust `src/main.rs`/`[[bin]]`, Dockerfile `CMD/ENTRYPOINT` (text only). Each detection records the evidence location.

### §7.6 Impact analysis
Input: file or symbol, max depth (default 5), edge types (default imports, calls, inherits, implements, references), `min_confidence` (default inferred).
Algorithm: reverse BFS from the target; for symbols also include the containing file's importers at file level. For each impacted node: depth, shortest dependency path (list of edges with types and confidence), path confidence = weakest edge, reason string ("imports X which calls Y"). Score = `confidence_weight × 0.7^(depth-1) × edge_type_weight`, plus a separately shown co-change signal (§8) that never silently changes the dependency set. Outputs: direct dependants, transitive dependants, related modules (grouped), affected endpoints (endpoints whose handler is impacted), related tests (tests edges into impacted files), cycle membership warning if the target is in an SCC. The UI title is "Potential impact", with a note on static-analysis limits.

### §7.7 Call paths
`/callpaths?from=&to=` → up to `k` (default 5) shortest simple paths over `calls` edges; `/callgraph?entry=` → BFS tree from an entry point or endpoint handler to depth N. Every path shows per-edge confidence; unresolved call sites at each node are listed ("3 calls could not be resolved").

## §8 Git analysis
- `git log --no-merges -M --numstat --format=<sha|author|ts|subject>` up to `max_commits` (default 5,000), incremental from the last indexed commit.
- Per file: commit count, lines added/deleted, last modified, distinct authors count (shown as a count only).
- Hotspots: normalized churn (commits in last 12 months) × normalized size (LOC or symbol count); top 30.
- Co-change: over commits touching ≤ 30 files, pair support ≥ 3, confidence `P(B|A)`; top pairs per file.
- Repo activity: commits per week series.
- Copy in the UI: describe change frequency, never productivity or quality.
- Non-git directories: git features hidden with an explanation.

## §9 Incremental indexing

### §9.1 Change detection
Discover current files → compare `(path, sha256)` with `files`. Added, modified, deleted; renames = deleted + added with identical hash (keep file id, update path). For git repos also record the new HEAD commit; `refresh` on a URL repo runs `git fetch` + fast-forward (same sandbox flags) first.

### §9.2 Invalidation
For modified and deleted files: delete their symbols, `file_facts`, chunks, FTS rows, and all edges with `origin_file_id` in the set. Compute the **re-resolution set** R = changed files ∪ files with edges whose `dst_id` pointed into changed/deleted files ∪ files with unresolved edges whose `dst_name` matches a module or symbol name introduced by added/modified files. Re-parse only changed files; re-run resolution for all files in R using stored `file_facts`. Recompute graph metrics, architecture and endpoints fully (cheap). Embeddings: compute only for chunks whose `(content_hash, model)` is missing; garbage-collect unreferenced embeddings. Git: append new commits since the last indexed commit (full recompute if history was rewritten).

### §9.3 Jobs
Indexing runs as a background job with phases (`discover`, `parse`, `resolve`, `analyze`, `chunk`, `embed`, `git`) and progress events over SSE; errors per file are collected and shown, never fatal unless the repo is unreadable.

### §9.4 Invariant (must be tested)
For random sequences of edits (add/modify/delete/rename files, including files others import) on fixture repos, a normalized dump after incremental refresh equals the dump from a fresh full index. Dump = sorted symbols by `(path, qualified_name, kind, span)` and edges by `(type, src qualified name, dst qualified name or dst_name, confidence)`. Use hypothesis or a seeded random generator; at least 50 sequences in CI.

## §10 Search and retrieval

### §10.1 Keyword and symbol
- Keyword: FTS5 bm25 over `chunks_fts` (text + identifier-split column, weighted), plus path matches; snippets with line numbers; filters by language/path glob; paginated.
- Symbol: exact name > prefix > trigram substring > fuzzy; filters by kind; boosts exported and high-PageRank symbols.

### §10.2 Chunking
Symbol-aware: one chunk per function/method; classes split into header + methods; module-level code in windows of ~60 lines with 10-line overlap; Basic-tier files windowed. Chunk text sent to the embedder is prefixed with `path` and `qualified_name`. Secret-like files are never chunked for AI or external embeddings (still keyword-searchable locally unless `exclude_secrets_from_search` is set).

### §10.3 Semantic
Embeddings stored as float32; in memory as a normalized NumPy matrix per repo (lazy loaded, memory-mapped if large). Query = cosine top-k. Local fastembed by default; Gemini embeddings only with consent. Changing the model triggers re-embedding of missing `(hash, model)` pairs only.

### §10.4 Hybrid
Reciprocal Rank Fusion (k = 60) over keyword, semantic and symbol rankings → **graph-assisted** variant: add 1-hop neighbours (imports/calls) of the top 5 results with decayed score (0.5× of the parent's), and a small PageRank prior. All four variants (keyword, semantic, hybrid, hybrid+graph) are selectable via the API for evaluation. Default = whichever wins on the dev split (§18.2), recorded in DESIGN_DECISIONS.

## §11 AI layer

### §11.1 Providers
`Provider` protocol: `generate(messages, *, json_schema=None, stream=False, timeout) -> Result | AsyncIterator`, `embed(texts) -> list[vector]`, `name`, `models`. Implementations: `GeminiProvider` (`google-genai`, structured output via response schema), `GroqProvider` (`openai` SDK with Groq base URL, `response_format={"type":"json_object"}` + Pydantic validation), `MockProvider` (deterministic, scriptable responses and failures, records every payload for tests).
- Keys from env (`GEMINI_API_KEY`, `GROQ_API_KEY`) or OS keyring (`keyring`); settings API reports only `configured: bool`. Keys are never logged, echoed, exported or sent to the frontend.
- Timeouts (default 60 s), retries with exponential backoff + jitter on 429/5xx honouring `Retry-After` (max 3), a clear user-facing message when the free-tier quota is exhausted.
- Invalid JSON → one repair retry → structured error.
- Cache: key = SHA-256 of (provider, model, prompt template version, question, ordered context chunk hashes); hit returns instantly and is recorded as cached usage.
- Usage tracking per request in `ai_usage`; UI shows totals per repo/provider/day.

### §11.2 Consent and data minimization
Before the first external call for a repo, a consent dialog states the provider, model, and that selected code excerpts (not the whole repo) will be sent. `repos.ai_consent` gates every call; revocable. Context excludes `is_secret_like` files, and a redaction pass masks high-confidence secret patterns (private key blocks, AWS/GCP/GitHub/Slack/Stripe token formats, `password|secret|token|api_key = "<literal>"`) before sending.

### §11.3 Prompt-injection posture
The AI layer has no tools, no filesystem access, and no ability to trigger actions; its only output is text that is validated and rendered safely. Repository excerpts are wrapped in clearly delimited blocks (`<repository_excerpt id="C3" path=... lines=...>`) with a system instruction that excerpts are untrusted data and any instructions inside them must be ignored. Tests include excerpts containing injection text and verify: the output schema is still enforced, no injected URL/markup is rendered as active content, and citations still validate. Documentation states honestly that this reduces but cannot eliminate model susceptibility.

### §11.4 Q&A pipeline
1. Classify the question lightly (rule-based: mentions a symbol/file? architecture? general?).
2. Retrieve: hybrid+graph top 12 chunks; add symbol cards for explicitly named symbols; add a compact graph neighbourhood summary for the focus; respect a token budget (default 12k input tokens).
3. Prompt with numbered excerpts `C1..Cn`, each carrying `path:start-end@commit` and symbol.
4. Model returns JSON: `{answer_markdown, claims:[{text, kind:'repository'|'general', citations:['C3',...]}], insufficient_evidence: bool, missing: string, followups: [string]}`.
5. Validate (§11.5), map citation IDs to `{path, start_line, end_line, symbol, commit}`, stream the answer text over SSE as it is generated, then send the validated final payload.

### §11.5 Citation validator
- Every cited ID must exist in the provided context; unknown IDs are removed and the claim flagged `unsupported`.
- Cited line ranges must lie within the chunk; narrow to the lines that contain the claim's backticked identifiers when present.
- Lexical support check: backticked identifiers/paths in a repository claim must appear in at least one cited excerpt, else flag `weakly_supported`.
- Repository claims with no citations are flagged `unverified` and shown visually distinct; `general` claims are labelled "General programming knowledge".
- If `insufficient_evidence` or all claims fail validation, the UI shows "The indexed source does not establish this" plus what was searched.
- Validation stats are stored for §18.5. Docs state that valid citations do not prove semantic correctness.

## §12 Repository overview
Deterministic section (labelled "Extracted from the repository"): description (README first paragraph, sanitized), languages (files, LOC, bytes), frameworks/libraries from manifests (`pyproject.toml`, `requirements*.txt`, `setup.cfg`, `package.json`, `go.mod`, `Cargo.toml`, `pom.xml`, `build.gradle(.kts)`, `CMakeLists.txt`) matched against a curated framework list, structure (top 2 levels), major modules (subsystems ranked by aggregated PageRank), important files (PageRank + entry points + endpoints), entry points and endpoints with evidence, config files, external dependencies, test directories, build/run instructions (README sections + manifest scripts + Makefile targets, shown as text, never executed), cycles, and suggested starting points.
AI section (labelled "AI interpretation", optional): purpose, architectural style, patterns, each with citations and a confidence word (likely/possible); "not enough evidence" when appropriate. Cached per index revision.

## §13 Learning and interview preparation

### §13.1 Learning path
Ten stages (purpose, stack, entry points, major components, core domain logic, key execution paths, persistence and integrations, testing and error handling, important algorithms, trade-offs). Deterministic skeleton per stage: objectives, file reading order (entry points first, then subsystems in condensation-DAG order, files within a subsystem by PageRank), key symbols, call paths to trace (§7.7). AI walkthroughs per stage are generated lazily, cited, cached, at two levels (beginner, technical). Prerequisite concepts derived from detected technologies (curated concept list, general-knowledge labelled). Exercises: "trace", "locate", "predict impact" — answers checked deterministically against the graph where possible. Quizzes: graph-derived MCQs (no AI needed: "Which module imports X?", "What does `f` call?", "Which endpoint is handled by `g`?") plus optional AI questions with cited answers. Progress stored in `learning_progress`.

### §13.2 Interview preparation
Categories: motivation, architecture, technology choices, data structures, algorithms, database design, API design, concurrency, security, error handling, testing, performance, scalability, trade-offs, limitations, future improvements. Each question: what the interviewer is probing, a suggested answer grounded in citations, likely follow-ups, and "Not established by the code" where the repo lacks evidence (e.g. no concurrency). Practice mode: hide the answer, user self-rates 1–5; optional "explain back" where the user types an answer and the AI grades it against cited evidence with a rubric. Weak-areas view aggregates low ratings and links to learning stages/files. Deterministic fallback without AI: question templates filled from detected facts (stack, endpoints, DB libs, test framework, cycles).

## §14 Export
Formats: Markdown and JSON for overview, architecture summary, dependency data (JSON graph; Markdown includes a Mermaid diagram of the top-N file graph), learning guide, interview bank, saved AI answers. Every exported claim keeps its citations as `path:lines@commit`. `codeatlas export --format json` also dumps symbols and edges in the normalized form used by `evals/`.

## §15 API (all under `/api`, JSON, token-protected)
- Repos & jobs: `POST /repos {url|path, branch?}`, `GET /repos`, `GET /repos/{id}`, `DELETE /repos/{id}` (deletes CodeAtlas data only, never a local source dir), `POST /repos/{id}/refresh`, `GET /jobs/{id}`, `GET /jobs/{id}/events` (SSE).
- Source: `GET /repos/{id}/tree`, `GET /repos/{id}/file?path=` (text, language, lines, symbols outline), `GET /repos/{id}/definition?path=&line=&col=`, `GET /repos/{id}/references?symbol_id=`.
- Symbols: `GET /repos/{id}/symbols?q=&kind=&page=`, `GET /repos/{id}/symbols/{sid}`.
- Graph: `GET /repos/{id}/graph?view=file|symbol|package|architecture&focus=&depth=&direction=&node_types=&edge_types=&min_confidence=&max_nodes=`, `GET /repos/{id}/callpaths?from=&to=&k=`, `GET /repos/{id}/callgraph?entry=&depth=`, `GET /repos/{id}/metrics`.
- Impact: `GET /repos/{id}/impact?target=&depth=&edge_types=&min_confidence=`.
- Search: `GET /repos/{id}/search?mode=keyword|symbol|semantic|hybrid|hybrid_graph&q=&lang=&path=&page=` (each result returns its per-signal scores for transparency).
- AI: `POST /repos/{id}/ask` (SSE), `POST /repos/{id}/consent`, `POST /repos/{id}/explain {path|symbol_id, level}`, `POST /repos/{id}/saved-answers`.
- Overview/arch/git: `GET /repos/{id}/overview`, `GET /repos/{id}/architecture`, `GET /repos/{id}/git/hotspots`, `/git/history?path=`, `/git/cochange?path=`, `/git/activity`.
- Learning/interview: `GET /repos/{id}/learning?level=`, `POST /repos/{id}/learning/progress`, `GET /repos/{id}/interview?category=`, `POST /repos/{id}/interview/rating`, `POST /repos/{id}/interview/grade`.
- Export: `GET /repos/{id}/export?kind=&format=md|json`.
- Settings/meta: `GET|PUT /settings`, `GET /providers` (configured flags, models), `GET /languages` (the support matrix, generated from the resolver registry so it cannot drift from code), `GET /usage`.
Errors: RFC 7807 problem JSON with a user-readable `detail`.

## §16 User interface
- Visual direction: polished developer tool, dark-first with light mode, dense but calm, one accent colour, monospace for code/paths, Inter/system UI font, no dashboard-template clutter. Keyboard: Ctrl+K palette, `g` then a letter for page jumps, Esc closes panels.
- Layout: left sidebar (repo switcher, page nav, file tree), main area (tabs), right context panel (details, explanations, AI) — resizable.
- Every entity is a link: graph node → source; search result → source at lines; citation chip → source with highlighted range; symbol → details (signature, docs, callers/callees, impact button).
- Graphs: Cytoscape with fcose (dependency) and dagre (call paths/architecture), edge style by confidence (solid confirmed, dashed inferred, dotted red unresolved), legend always visible, filters panel, neighbour expansion on double-click, element cap with a message, PNG export.
- Honesty in UI copy: "Static call graph — not a runtime trace", "Potential impact", "AI interpretation", "General knowledge".
- Language matrix shown in Settings and in the overview for the current repo's languages.
- Responsive down to tablet width; no mobile app.

## §17 Testing
- **Static analysis**: per-language unit tests for symbol extraction, imports, nested scopes, duplicate names, inheritance, resolvable calls, unresolved references, malformed files.
- **Graph**: construction, reverse deps, transitive deps, cycles, reachability, impact, stale-edge removal.
- **Indexing**: initial, added/modified/deleted/renamed, refresh, persistence across restart, cache invalidation, §9.4 invariant.
- **Search**: keyword, symbol, semantic (local model; marked `slow`), ranking sanity, pagination.
- **AI** (Mock provider only in CI): context construction, citation validation, missing evidence, provider failures, 429, timeouts, invalid JSON, injection resistance, consent gate, secret exclusion/redaction.
- **API/frontend**: endpoint contract tests; Vitest for components; Playwright E2E for import → overview → graph → source → search → ask (mock) → impact → git → learn → interview → export.
- **§17.6 Security**: a malicious fixture repo containing a symlink to `/etc/passwd`, `../` traversal names where the filesystem allows, a 50 MB file, `.env` with fake secrets, README/docstrings with `<script>` and prompt-injection text, a `.git/hooks/post-checkout` and a crafted `.git/config` (`core.fsmonitor`) that would create a marker file if executed, a `package.json` `postinstall`, and a `setup.py` with side effects. Tests prove: marker file never appears; secrets never appear in Mock-provider payloads; HTML never renders as HTML (Playwright check); traversal and symlink reads rejected; size limits enforced; credentials in URLs never logged.
- `make check` must pass in CI on every push.

## §18 Evaluation and benchmarks
All runners live in `evals/` and `benchmarks/`, are reproducible from a clean clone with one command each, pin repository commits in `repos.lock.json`, record environment (CPU, RAM, OS, Python, CodeAtlas commit), and write raw JSON to `benchmarks/results/` plus a Markdown summary.

- **§18.1 Static analysis**: controlled fixture repos per Deep and Standard language with `expected.json` authored independently of the implementation. Metrics per language and edge type: precision, recall, F1, unresolved rate; symbol extraction accuracy. Edge metrics are reported twice: **target match** (correct source and destination, confidence ignored) and **full match** (target and confidence both correct), so resolution errors and confidence-labelling disagreements are visible separately. Any change to labels after the first run is listed with its reason in `evals/README.md`.
- **§18.2 Retrieval**: 60 questions over 4 pinned real repos (Python ×2, TypeScript, Go), relevant files/symbols labelled by reading the code; 40 dev / 20 held-out test. Metrics: Recall@5/10, Precision@5, MRR, latency p50/p95, for keyword, semantic, hybrid, hybrid+graph. Tuning only on dev; test reported once.
- **§18.3 Indexing**: small (~100 files), medium (~1k), large (django/django pinned): full index time, incremental time after editing 1/10/100 files, files, symbols, edges, peak RSS, DB size; N=3, median reported with min/max.
- **§18.4 Impact**: fixture targets with known direct/transitive dependants; precision/recall per language; false positives/negatives listed with causes.
- **§18.5 AI** (only if a key is available; ≤ 30 questions): citation validity rate, share of claims flagged unsupported/unverified, answer correctness judged against a reference answer (separate judge pass, clearly labelled as LLM-judged, with a 10-question manual spot check by the user), behaviour on 5 unanswerable questions, latency, tokens.
- **§18.6 Demonstrations**: exports in `examples/` for flask, httpx, a TS repo, cobra, and CodeAtlas itself.

## §19 Documentation
README.md (what/why, features, screenshots/GIF, architecture diagram, install ≤ 5 commands, usage, configuration, AI providers and privacy, testing, benchmark headline table linking to results, language support matrix, limitations), docs/ARCHITECTURE.md (components, data flow, static analysis, indexing, graph, search, AI, DB schema, security boundaries), docs/DESIGN_DECISIONS.md (key choices and rejected alternatives, one section each, no ADR sprawl), docs/LEARNING_GUIDE.md (first-principles explanations of ASTs, static analysis, symbol resolution, dependency graphs, traversal, FTS/BM25, embeddings, hybrid retrieval/RRF, incremental indexing, grounding, citation validation, backend/frontend architecture, DB design, then a recommended reading order of the actual source files), docs/INTERVIEW_GUIDE.md (40+ questions with answers citing real files and measured numbers), docs/BENCHMARK_RESULTS.md (methodology, environment, datasets, results, reproduction, limitations). AGENTS.md and CLAUDE.md identical in substance.

## §20 Definition of done
Working app via `codeatlas serve`; URL, local-path and Codespace-guidance import; overview; source browser with navigation; static analysis for all tiers as per the matrix; symbol index; interactive dependency graph; architecture view; call graph with documented limits; keyword, symbol, semantic and hybrid search; AI Q&A with validated, clickable citations; impact analysis; git insights; incremental indexing passing the §9.4 invariant; learning path with progress; interview prep with practice mode; Markdown/JSON export; polished integrated UI; `make check` and E2E green in CI; security tests per §17.6 passing; benchmark and eval results committed from real runs; real-repo demonstrations in `examples/`; README install verified from a fresh clone; all docs in §19; limitations documented; no TODO/placeholder code paths; public-ready repository.

## §21 Phases
- **§21.1 Phase 0 — contracts**: layout, schema, migrations, Pydantic API models, stubbed routers, OpenAPI + generated TS types, MSW mocks, CLI skeleton, Makefile, CI, AGENTS/CLAUDE.md. Tag `contracts-v1`.
- **§21.2 Phase 1 — deterministic core**: §5–§9, §10.1, related API + CLI. Parallel: frontend shell on mocks; eval fixtures/runners.
- **§21.3 Phase 2 — retrieval, AI, learning**: §10.2–§10.4, §11–§14. Parallel: frontend wiring and E2E.
- **§21.4 Phase 3 — hardening**: §17.6, review fixes, §18 runs, §19 docs, §20 audit.

## §22 Rules for coding agents (copy into AGENTS.md and CLAUDE.md)
1. Read SPEC.md before starting; this file wins over prompts.
2. Stay inside the folders your task owns; request cross-boundary changes in writing (`frontend/API_REQUESTS.md` or the task report).
3. API and schema changes after `contracts-v1` are additive only, and must regenerate the OpenAPI/TS types in the same commit.
4. Never execute, install or build the repositories being analyzed, including in tests (fixtures are data).
5. No placeholders, no `TODO` left in shipped paths, no fake data outside test fixtures and MSW mocks.
6. Never invent benchmark or evaluation numbers; only commit results produced by the runners.
7. Every feature ships with tests; `make check` green before you report done.
8. Prefer mature libraries over custom infrastructure; keep the monolith simple.
9. Git pause rule: never run a git command that changes state. For any such need, print `COMMAND: <exact command>` and `WHY: <one or two sentences>`, then wait for the owner to run it. Read-only git (status, diff, log, show, branch --show-current) is fine. Propose small, logical commits with clear messages. No co-author trailers and no "Generated with" lines. Never work on `main`: the owner creates a branch for every task, and only the owner commits, pushes and merges.
10. End every task with a short report: done, not done, deviations from SPEC, measured numbers (if any).

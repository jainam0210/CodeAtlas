# CodeAtlas

**Understand an unfamiliar codebase, with evidence.** CodeAtlas reads a Git repository on your machine, resolves its imports and calls into a graph, and lets you explore it: architecture, dependencies, search, change impact, a learning path, and AI answers that cite the lines they rest on. It never runs, installs or builds the code it reads.

![Demo: overview, dependency graph, semantic search, an answer with citations, and impact analysis of Flask](docs/assets/demo.gif)

![Overview of Flask in CodeAtlas](docs/assets/overview.png)

<sub>pallets/flask 3.1.2. The answer in the demo comes from the built-in mock provider, so no API key was used; search, citations and highlighting are real. [How the images were made](docs/assets/README.md)</sub>

## Why

Reading new code means asking the same questions each time: what are the parts, where does it start, what breaks if I change this? Searching for text is slow, and a chat assistant answers without showing what it knows and what it guesses.

CodeAtlas states how sure it is. Every relationship is **confirmed**, **inferred** or **unresolved**, with a reason. Everything except AI answers works without a key and without sending code anywhere.

## Features

- **Overview:** languages, frameworks, entry points, HTTP endpoints and commands, each linked to its source
- **Graphs:** file dependencies, static calls, subsystems and layers, import cycles, centrality
- **Search:** keyword, symbol, semantic and hybrid
- **Impact:** what depends on a file or symbol, ranked, with the path that leads there
- **Ask:** streamed answers whose citations are checked against the source they were given
- **Git insights:** hotspots, history and files that change together
- **Learn and interview:** a staged reading path, exercises checked against the graph, and interview questions about the repository
- **Export:** Markdown and JSON. See [examples](examples/README.md) for Flask, HTTPX, Zod, Cobra and CodeAtlas itself

| | |
| --- | --- |
| ![Dependency graph](docs/assets/dependencies.png) Dependencies | ![Architecture](docs/assets/architecture.png) Architecture |
| ![Semantic search](docs/assets/search.png) Semantic search | ![Cited lines highlighted in the source](docs/assets/source-citation.png) A citation in the source |
| ![Impact analysis](docs/assets/impact.png) Impact | ![Answer with citations from the mock provider](docs/assets/ask.png) Ask (mock provider) |
| ![Learning path](docs/assets/learn.png) Learn | ![Interview questions](docs/assets/interview.png) Interview |

## Install

You need Git, [uv](https://docs.astral.sh/uv/), [pnpm](https://pnpm.io/) and Node.js 22.12 or newer, on Linux or macOS. Development and measurement were on Linux; macOS is not tested.

```sh
git clone https://github.com/jainam0210/CodeAtlas.git
cd CodeAtlas
make install
make build
uv run codeatlas serve
```

`serve` prints a sign-in URL and opens it in your browser. Paste a repository URL or a local path to import it.

The first index downloads the embedding model (about 610 MB). Embedding is slow on a CPU; everything except semantic search is usable while it runs. To skip it, start with `CODEATLAS_EMBEDDINGS=off uv run codeatlas serve`.

## Usage

**Command line**

```sh
uv run codeatlas import https://github.com/pallets/flask   # or a local path; prints the id
uv run codeatlas refresh <repo-id>                         # index only what changed
uv run codeatlas index <repo-id>                           # rebuild completely
uv run codeatlas export <repo-id> --kind overview --format md --out overview.md
uv run codeatlas --help
```

**Development**

```sh
make dev        # backend with reload + Vite; open the sign-in URL it prints last
make dev-mock   # only the UI, on fixture data, at http://127.0.0.1:5173
```

Every start creates a new token, so a 401 page means that you need the newest URL. `make dev` prints it again after each backend reload.

## Configuration

Settings are environment variables with the prefix `CODEATLAS_`; all of them are in [`codeatlas/config.py`](codeatlas/config.py).

| Variable | Default | Meaning |
| --- | --- | --- |
| `CODEATLAS_HOME` | `~/.local/share/codeatlas` | Databases, clones and models |
| `CODEATLAS_PORT` | 8765 | Port on 127.0.0.1 |
| `CODEATLAS_EMBEDDINGS` | on | `off` disables semantic search and the model download |
| `CODEATLAS_MAX_FILES` | 20,000 | Files indexed per repository |
| `CODEATLAS_PARSE_WORKERS` | 0 | 0 means CPU count − 1, at most 6 |
| `CODEATLAS_EMBED_THREADS` | 0 | 0 means CPU count, at most 8 |

### AI providers and keys

AI is off until you choose a provider in **Settings**. Set a key in the environment before starting, or store it in the OS keyring. CodeAtlas never asks for a key in the browser, and never logs or stores one.

```sh
export GEMINI_API_KEY=...                    # or GROQ_API_KEY
uv run keyring set codeatlas gemini          # alternative: the OS keyring (or: groq)
```

The offered models are ones with a free tier when this was written; check your provider's current limits. **On Gemini's free tier, Google may use what you send to improve its products.**

#### Keeping keys out of the repository

Store keys in a file outside the project, readable only by you:

```bash
mkdir -p ~/.config/codeatlas
printf 'GEMINI_API_KEY=...\nGROQ_API_KEY=...\n' > ~/.config/codeatlas/.env
chmod 600 ~/.config/codeatlas/.env
```

Optionally add a shortcut that loads them only for CodeAtlas (they are not exported to
your shell or other programs):

```bash
echo "alias ca-dev='cd /path/to/CodeAtlas && (set -a; source ~/.config/codeatlas/.env; set +a; make dev)'" >> ~/.bashrc
source ~/.bashrc
ca-dev
```

Replace `/path/to/CodeAtlas` with your clone's location. Never put keys in a `.env` file
inside the repository.

### What leaves your machine

| When | What | Where |
| --- | --- | --- |
| Importing a URL | Git requests | The Git host |
| First index | Model download; no repository data | Hugging Face |
| AI features, after you grant consent | Your question, selected excerpts and facts | The chosen provider |
| Gemini embeddings, after a **separate** grant | All indexed chunks, and each semantic query | Google |

Consent is per repository and provider, is checked each time something is sent, and can be withdrawn in Settings. Files such as `.env` and private keys are never sent, and text that looks like a secret is redacted. Redaction uses patterns and can miss an unusual secret, so do not grant consent for code that must stay private.

## Architecture

```mermaid
flowchart LR
  UI["React app"] -->|"HTTP, SSE"| API["FastAPI<br/>127.0.0.1"]
  CLI["CLI"] --> PIPE
  API --> PIPE["Indexing pipeline"]
  PIPE -->|"discover, parse, resolve,<br/>chunk, embed"| DB[("SQLite<br/>one per repository")]
  REPO[/"Repository<br/>read only"/] --> PIPE
  API --> READ["Graph, search,<br/>learning, export"] --> DB
  API --> AI["AI layer"] --> READ
  AI -->|"with consent"| LLM["Gemini or Groq"]
```

A refresh parses only changed files and resolves them again together with the files that depend on them; a test checks that the result equals a full rebuild. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Measured results

From one laptop (Intel Core Ultra 7 155H, 14.5 GiB RAM, not idle) on 16 December 2026. Conditions, errors and raw output: [docs/BENCHMARK_RESULTS.md](docs/BENCHMARK_RESULTS.md).

| What | Result |
| --- | --- |
| Edges, 115 labelled in 9 languages | F1 **0.926** for the target, 0.909 with the confidence. With the labels before 13 were corrected: 0.918 and 0.797 |
| Direct change impact, 45 targets | Precision 0.707, recall 0.983 |
| Semantic search, 20 held-out questions | A relevant file in the top 10 for **0.950** of questions, MRR 0.607 |
| Full index without embeddings | httpx (115 files) 1.58 s · Poetry (860) 4.49 s · Django (5,413) 30.58 s |
| Refresh after editing one file, without embeddings | 0.25 s · 0.41 s · 4.26 s |
| Full index with local embeddings | 4 min · 14.5 min · 2 h 51 min (Django: one run) |
| AI answers, 25 questions | 8 failed at the provider. All 27 citations valid, but only **6 of 13** answers judged correct by an LLM |

The static and impact fixtures are small and adversarial. They show which constructs work, not how often a real project resolves.

## Language support

`full`: resolved through the language's own rules. `partial`: heuristic, or only some frameworks. `none`: not extracted. All languages have keyword and semantic search.

<!-- language-matrix:start (generated by scripts/gen_language_matrix.py) -->
| Language | Tier | Symbols | Imports | Calls | Inheritance | Endpoints | Test mapping |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Python | deep | full | full | full | full | full | partial |
| TypeScript | deep | full | full | full | full | partial | partial |
| JavaScript | deep | full | full | full | full | partial | partial |
| Go | standard | full | full | partial | partial | partial | partial |
| Java | standard | full | full | partial | full | partial | partial |
| Kotlin | standard | full | full | partial | full | none | partial |
| Rust | standard | full | full | partial | partial | none | partial |
| C | standard | full | full | partial | none | none | partial |
| C++ | standard | full | full | partial | partial | none | partial |

**Basic tier** (browse and search only): markdown, restructuredtext, text, yaml, toml, json, ini, xml, sql, shell, powershell, batch, dockerfile, makefile, cmake, html, css, vue, svelte, ruby, php, csharp, swift, scala, lua, perl, r, dart, elixir, haskell, protobuf, graphql, terraform, gradle, groovy, env, gitignore.
<!-- language-matrix:end -->

## Known limitations

- **Static analysis only.** Reflection, dependency injection and other dynamic behaviour are missed or `unresolved`.
- **Embedding large repositories takes hours on a CPU:** 2 h 51 min for Django on the laptop above.
- **Ask often cites documentation instead of code.** That happened in 7 of 10 answers checked by hand, and in 4 of them documentation was the only source. A valid citation shows that the text exists, not that the answer is right.
- **Generated copies without a marker,** such as Zod's `deno/lib`, are indexed beside their source and take up results.
- **Some resolver cases are wrong or missing:** the order of Python star imports, a Python import that a module-level variable replaces, Rust `use` inside functions, child modules of `src/bin/*.rs`, and C++ base classes across namespaces.
- **One user, one machine.** There are no accounts. Do not expose the server to a network.

The full list is in [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md#known-limitations-after-review).

## Testing

```sh
make check                                              # lint, types, unit tests, API contract
pnpm --dir e2e exec playwright install chromium         # once
make e2e                                                # browser tests, on mocks and on the real server
uv run pytest -m slow                                   # real embedding model and memory budget
uv run codeatlas eval static                            # also: impact, retrieval, ai
```

## Documentation

[docs/](docs/README.md) has the architecture, the design decisions, a [learning guide](docs/LEARNING_GUIDE.md) to the ideas and the source, and a [technical Q&A](docs/TECHNICAL_QA.md). Contributors and coding agents start with [SPEC.md](SPEC.md) and [CLAUDE.md](CLAUDE.md), which is identical to [AGENTS.md](AGENTS.md).

## License

CodeAtlas is released under the [MIT License](LICENSE).

# Architecture summary: codeatlas

- Commit: `1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- Generated: 2026-12-16T17:57:14.692030Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Subsystems (grouping depth 2)

| Subsystem | Layer hint | Files | LOC | PageRank | Depends on |
|---|---|---|---|---|---|
| `frontend/src` | other (no layer hint in the directory names) | 58 | 28170 | 0.1645 | none |
| `tests/fixtures` | tests (100% of its files are tests) | 60 | 375 | 0.1324 | none |
| `evals/fixtures` | other (no layer hint in the directory names) | 72 | 2414 | 0.1282 | none |
| `codeatlas/server` | interface (directory name 'server') | 33 | 4157 | 0.1024 | `codeatlas`, `codeatlas/ai`, `codeatlas/export`, `codeatlas/gitinfo`, `codeatlas/graph`, `codeatlas/indexing`, `codeatlas/ingest`, `codeatlas/learning`, `codeatlas/overview`, `codeatlas/resolve`, `codeatlas/search`, `codeatlas/store` |
| `codeatlas/parsing` | other (no layer hint in the directory names) | 46 | 3530 | 0.0748 | `codeatlas/ai`, `codeatlas/ingest` |
| `codeatlas` | other (no layer hint in the directory names) | 5 | 431 | 0.0536 | `codeatlas/server` |
| `codeatlas/ai` | other (no layer hint in the directory names) | 23 | 3019 | 0.0532 | `codeatlas`, `codeatlas/graph`, `codeatlas/ingest`, `codeatlas/search`, `codeatlas/server`, `codeatlas/store` |
| `tests` | tests (100% of its files are tests) | 35 | 10778 | 0.0433 | `codeatlas`, `codeatlas/ai`, `codeatlas/export`, `codeatlas/gitinfo`, `codeatlas/graph`, `codeatlas/indexing`, `codeatlas/ingest`, `codeatlas/learning`, `codeatlas/overview`, `codeatlas/parsing`, `codeatlas/resolve`, `codeatlas/search`, `codeatlas/server`, `codeatlas/store` |
| `codeatlas/store` | persistence (directory name 'store') | 16 | 1623 | 0.0407 | `codeatlas`, `codeatlas/indexing`, `codeatlas/ingest`, `codeatlas/parsing`, `codeatlas/resolve` |
| `codeatlas/resolve` | other (no layer hint in the directory names) | 10 | 3499 | 0.0245 | `codeatlas/ingest`, `codeatlas/parsing` |
| `codeatlas/ingest` | other (no layer hint in the directory names) | 6 | 945 | 0.0189 | `codeatlas` |
| `benchmarks/results` | other (no layer hint in the directory names) | 17 | 43324 | 0.0186 | none |
| `frontend` | other (no layer hint in the directory names) | 15 | 545 | 0.0174 | none |
| `evals` | other (no layer hint in the directory names) | 10 | 2481 | 0.0170 | `benchmarks` |
| `.` | other (no layer hint in the directory names) | 13 | 1024 | 0.0143 | none |
| `codeatlas/search` | other (no layer hint in the directory names) | 6 | 1079 | 0.0119 | `codeatlas`, `codeatlas/ai`, `codeatlas/graph`, `codeatlas/server`, `codeatlas/store` |
| `codeatlas/learning` | other (no layer hint in the directory names) | 8 | 2196 | 0.0109 | `codeatlas/ai`, `codeatlas/graph`, `codeatlas/overview`, `codeatlas/search`, `codeatlas/server`, `codeatlas/store` |
| `codeatlas/graph` | other (no layer hint in the directory names) | 5 | 1537 | 0.0107 | `codeatlas/gitinfo`, `codeatlas/resolve`, `codeatlas/server`, `codeatlas/store` |
| `codeatlas/indexing` | other (no layer hint in the directory names) | 5 | 1593 | 0.0105 | `codeatlas`, `codeatlas/ai`, `codeatlas/gitinfo`, `codeatlas/graph`, `codeatlas/ingest`, `codeatlas/parsing`, `codeatlas/resolve`, `codeatlas/search`, `codeatlas/store` |
| `codeatlas/gitinfo` | other (no layer hint in the directory names) | 4 | 902 | 0.0093 | `codeatlas/ingest`, `codeatlas/store` |
| `e2e/support` | tests (100% of its files are tests) | 4 | 103 | 0.0076 | `codeatlas/server` |
| `e2e/tests` | tests (100% of its files are tests) | 6 | 596 | 0.0066 | `e2e/support`, `frontend/src` |
| `e2e` | tests (100% of its files are tests) | 5 | 91 | 0.0055 | `e2e/support` |
| `codeatlas/overview` | other (no layer hint in the directory names) | 4 | 893 | 0.0052 | `codeatlas/ai`, `codeatlas/graph`, `codeatlas/search`, `codeatlas/server`, `codeatlas/store` |
| `scripts` | other (no layer hint in the directory names) | 4 | 222 | 0.0044 | `codeatlas`, `codeatlas/indexing`, `codeatlas/server`, `codeatlas/store` |
| `codeatlas/export` | other (no layer hint in the directory names) | 3 | 548 | 0.0037 | `codeatlas`, `codeatlas/ai`, `codeatlas/graph`, `codeatlas/learning`, `codeatlas/overview`, `codeatlas/search`, `codeatlas/server`, `codeatlas/store` |
| `benchmarks` | other (no layer hint in the directory names) | 3 | 379 | 0.0034 | `evals` |
| `docs` | other (no layer hint in the directory names) | 3 | 821 | 0.0033 | none |
| `evals/retrieval` | other (no layer hint in the directory names) | 3 | 863 | 0.0033 | none |

## Layers

1. **other**: `.`, `benchmarks`, `benchmarks/results`, `codeatlas`, `codeatlas/ai`, `codeatlas/export`, `codeatlas/gitinfo`, `codeatlas/graph`, `codeatlas/indexing`, `codeatlas/ingest`, `codeatlas/learning`, `codeatlas/overview`, `codeatlas/parsing`, `codeatlas/resolve`, `codeatlas/search`, `docs`, `evals`, `evals/fixtures`, `evals/retrieval`, `frontend`, `frontend/src`, `scripts`
2. **interface**: `codeatlas/server`
3. **persistence**: `codeatlas/store`
4. **tests**: `e2e`, `e2e/support`, `e2e/tests`, `tests`, `tests/fixtures`

## Layer observations (not errors)

- none

## Integrations

- ai-sdk: `openai`
- cloud-sdk: `google`, `google-genai`
- db-driver: `sqlite3`
- http-client: `httpx`, `net/http`, `requests`, `urllib`

## Import cycles

- 4 files: `tests/fixtures/import_cycles/python/flasklike/__init__.py`, `tests/fixtures/import_cycles/python/flasklike/helpers.py`, `tests/fixtures/import_cycles/python/flasklike/stars.py`, `tests/fixtures/import_cycles/python/flasklike/views.py`
- 3 files: `tests/fixtures/import_cycles/typescript/barrel.ts`, `tests/fixtures/import_cycles/typescript/local.ts`, `tests/fixtures/import_cycles/typescript/second.ts`
- 2 files: `codeatlas/ai/budget.py`, `codeatlas/ai/context.py`
- 2 files: `evals/fixtures/c/include/left.h`, `evals/fixtures/c/include/right.h`
- 2 files: `evals/fixtures/rust/src/leaf.rs`, `evals/fixtures/rust/src/lib.rs`

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._

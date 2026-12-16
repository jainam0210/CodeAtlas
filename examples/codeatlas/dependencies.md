# Dependency data: codeatlas

- Commit: `1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- Generated: 2026-12-16T17:57:15.982779Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## File dependency graph (top 30 files by PageRank)

Solid arrows are confirmed imports, dotted arrows inferred ones.

```mermaid
graph LR
  n0["codeatlas/config.py"]
  n1["codeatlas/server/models/common.py"]
  n2["frontend/src/api/types.ts"]
  n3["frontend/src/api/schema.d.ts"]
  n4["codeatlas/parsing/facts.py"]
  n5["tests/fixtures/import_cycles/python/flasklike/__init__.py"]
  n6["codeatlas/ai/redaction.py"]
  n7["evals/fixtures/c/include/left.h"]
  n8["evals/fixtures/c/include/right.h"]
  n9["codeatlas/resolve/context.py"]
  n10["codeatlas/store/db.py"]
  n11["tests/fixtures/import_cycles/python/flasklike/stars.py"]
  n12["tests/fixtures/import_cycles/python/flasklike/views.py"]
  n13["frontend/src/mocks/fixtures/base.ts"]
  n14["frontend/src/api/reachability.ts"]
  n15["codeatlas/store/index_store.py"]
  n16["frontend/src/features/common.ts"]
  n17["evals/common.py"]
  n18["codeatlas/ingest/sources.py"]
  n19["codeatlas/resolve/common.py"]
  n20["tests/fixtures/import_cycles/typescript/second.ts"]
  n21["codeatlas/parsing/modules.py"]
  n22["frontend/src/api/client.ts"]
  n23["codeatlas/store/app_store.py"]
  n24["codeatlas/ai/providers/base.py"]
  n25["tests/fixtures/repos/tsweb/src/lib/format.ts"]
  n26["codeatlas/server/problems.py"]
  n27["codeatlas/server/models/graph.py"]
  n28["tests/fixtures/import_cycles/typescript/barrel.ts"]
  n29["frontend/src/mocks/handlers.ts"]
  n19 --> n9
  n19 --> n4
  n9 --> n4
  n9 --> n21
  n1 --> n0
  n27 --> n1
  n26 --> n1
  n23 --> n10
  n23 --> n0
  n15 --> n9
  n15 --> n10
  n15 --> n4
  n7 --> n8
  n8 --> n7
  n22 --> n14
  n22 --> n3
  n22 --> n2
  n2 --> n3
  n13 --> n2
  n29 --> n2
  n29 --> n13
  n5 --> n11
  n5 --> n12
  n11 --> n5
  n12 --> n5
  n28 --> n20
  n20 --> n28
  n18 --> n0
```

## All files

| File | Imports | Imported by | PageRank |
|---|---|---|---|
| `.github/workflows/ci.yml` | 0 | 0 | 0.0011 |
| `.gitignore` | 0 | 0 | 0.0011 |
| `.python-version` | 0 | 0 | 0.0011 |
| `AGENTS.md` | 0 | 0 | 0.0011 |
| `CLAUDE.md` | 0 | 0 | 0.0011 |
| `ISSUES.md` | 0 | 0 | 0.0011 |
| `Makefile` | 0 | 0 | 0.0011 |
| `README.md` | 0 | 0 | 0.0011 |
| `REVIEW.md` | 0 | 0 | 0.0011 |
| `SPEC.md` | 0 | 0 | 0.0011 |
| `benchmarks/README.md` | 0 | 0 | 0.0011 |
| `benchmarks/__init__.py` | 0 | 0 | 0.0011 |
| `benchmarks/results/.gitkeep` | 0 | 0 | 0.0011 |
| `benchmarks/results/ai.json` | 0 | 0 | 0.0011 |
| `benchmarks/results/ai.md` | 0 | 0 | 0.0011 |
| `benchmarks/results/impact.json` | 0 | 0 | 0.0011 |
| `benchmarks/results/impact.md` | 0 | 0 | 0.0011 |
| `benchmarks/results/indexing-large.json` | 0 | 0 | 0.0011 |
| `benchmarks/results/indexing-large.md` | 0 | 0 | 0.0011 |
| `benchmarks/results/indexing-medium.json` | 0 | 0 | 0.0011 |
| `benchmarks/results/indexing-medium.md` | 0 | 0 | 0.0011 |
| `benchmarks/results/indexing-small.json` | 0 | 0 | 0.0011 |
| `benchmarks/results/indexing-small.md` | 0 | 0 | 0.0011 |
| `benchmarks/results/retrieval-dev.json` | 0 | 0 | 0.0011 |
| `benchmarks/results/retrieval-dev.md` | 0 | 0 | 0.0011 |
| `benchmarks/results/retrieval-test.json` | 0 | 0 | 0.0011 |
| `benchmarks/results/retrieval-test.md` | 0 | 0 | 0.0011 |
| `benchmarks/results/static.json` | 0 | 0 | 0.0011 |
| `benchmarks/results/static.md` | 0 | 0 | 0.0011 |
| `benchmarks/run_indexing.py` | 11 | 1 | 0.0012 |
| `codeatlas/__init__.py` | 0 | 4 | 0.0022 |
| `codeatlas/__main__.py` | 1 | 0 | 0.0011 |
| `codeatlas/ai/__init__.py` | 0 | 8 | 0.0018 |
| `codeatlas/ai/budget.py` | 10 | 10 | 0.0021 |
| `codeatlas/ai/cache.py` | 7 | 5 | 0.0015 |
| `codeatlas/ai/citations.py` | 6 | 8 | 0.0023 |
| `codeatlas/ai/client.py` | 22 | 10 | 0.0021 |
| `codeatlas/ai/consent.py` | 7 | 4 | 0.0015 |
| `codeatlas/ai/context.py` | 15 | 8 | 0.0020 |
| `codeatlas/ai/embedding.py` | 11 | 1 | 0.0013 |
| `codeatlas/ai/errors.py` | 6 | 15 | 0.0041 |
| `codeatlas/ai/grounded.py` | 14 | 7 | 0.0016 |
| `codeatlas/ai/keys.py` | 3 | 4 | 0.0026 |
| `codeatlas/ai/models.py` | 12 | 2 | 0.0012 |
| `codeatlas/ai/prompts.py` | 7 | 8 | 0.0021 |
| `codeatlas/ai/providers/__init__.py` | 0 | 0 | 0.0011 |
| `codeatlas/ai/providers/base.py` | 4 | 9 | 0.0053 |
| `codeatlas/ai/providers/gemini.py` | 7 | 1 | 0.0011 |
| `codeatlas/ai/providers/groq.py` | 6 | 2 | 0.0015 |
| `codeatlas/ai/providers/mock.py` | 10 | 8 | 0.0021 |
| `codeatlas/ai/qa.py` | 25 | 2 | 0.0012 |
| `codeatlas/ai/redaction.py` | 2 | 11 | 0.0090 |
| `codeatlas/ai/saved.py` | 9 | 2 | 0.0012 |
| `codeatlas/ai/schemas.py` | 3 | 10 | 0.0029 |
| `codeatlas/ai/stream_json.py` | 3 | 2 | 0.0015 |
| `codeatlas/cli.py` | 13 | 3 | 0.0025 |
| `codeatlas/config.py` | 5 | 35 | 0.0467 |
| `codeatlas/export/__init__.py` | 0 | 1 | 0.0011 |
| `codeatlas/export/builders.py` | 26 | 1 | 0.0013 |
| `codeatlas/export/markdown.py` | 8 | 2 | 0.0013 |
| `codeatlas/gitinfo/__init__.py` | 0 | 3 | 0.0014 |
| `codeatlas/gitinfo/history.py` | 14 | 4 | 0.0016 |
| `codeatlas/gitinfo/repo.py` | 9 | 5 | 0.0019 |
| `codeatlas/gitinfo/runner.py` | 10 | 8 | 0.0043 |
| `codeatlas/graph/__init__.py` | 0 | 2 | 0.0013 |
| `codeatlas/graph/architecture.py` | 11 | 6 | 0.0017 |
| `codeatlas/graph/impact.py` | 13 | 3 | 0.0014 |
| `codeatlas/graph/model.py` | 11 | 16 | 0.0045 |
| `codeatlas/graph/views.py` | 8 | 5 | 0.0018 |
| `codeatlas/indexing/__init__.py` | 0 | 4 | 0.0015 |
| `codeatlas/indexing/chunking.py` | 7 | 5 | 0.0034 |
| `codeatlas/indexing/jobs.py` | 27 | 7 | 0.0020 |
| `codeatlas/indexing/locks.py` | 9 | 2 | 0.0013 |
| `codeatlas/indexing/pipeline.py` | 32 | 7 | 0.0024 |
| `codeatlas/ingest/__init__.py` | 0 | 2 | 0.0018 |
| `codeatlas/ingest/classify.py` | 3 | 3 | 0.0028 |
| `codeatlas/ingest/discovery.py` | 13 | 5 | 0.0028 |
| `codeatlas/ingest/languages.py` | 4 | 4 | 0.0023 |
| `codeatlas/ingest/safety.py` | 8 | 8 | 0.0028 |
| `codeatlas/ingest/sources.py` | 8 | 7 | 0.0064 |
| `codeatlas/learning/__init__.py` | 0 | 2 | 0.0012 |
| `codeatlas/learning/concepts.py` | 4 | 1 | 0.0011 |
| `codeatlas/learning/exercises.py` | 7 | 2 | 0.0014 |
| `codeatlas/learning/graphq.py` | 5 | 4 | 0.0018 |
| `codeatlas/learning/interview.py` | 25 | 2 | 0.0012 |
| `codeatlas/learning/path.py` | 31 | 2 | 0.0012 |
| `codeatlas/learning/progress.py` | 10 | 3 | 0.0015 |
| `codeatlas/learning/quiz.py` | 6 | 2 | 0.0014 |
| `codeatlas/overview/__init__.py` | 0 | 0 | 0.0011 |
| `codeatlas/overview/facts.py` | 17 | 5 | 0.0015 |
| `codeatlas/overview/frameworks.py` | 1 | 3 | 0.0014 |
| `codeatlas/overview/interpret.py` | 12 | 2 | 0.0012 |
| `codeatlas/parsing/__init__.py` | 0 | 4 | 0.0021 |
| `codeatlas/parsing/configs.py` | 6 | 2 | 0.0015 |
| `codeatlas/parsing/facts.py` | 4 | 17 | 0.0168 |
| `codeatlas/parsing/lang_python.py` | 5 | 0 | 0.0011 |
| `codeatlas/parsing/lang_std.py` | 7 | 0 | 0.0011 |
| `codeatlas/parsing/lang_ts.py` | 8 | 0 | 0.0011 |
| `codeatlas/parsing/modules.py` | 1 | 4 | 0.0057 |
| `codeatlas/parsing/python_ast.py` | 7 | 0 | 0.0011 |
| `codeatlas/parsing/queries/c/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/c/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/c/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/c/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/cpp/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/cpp/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/cpp/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/cpp/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/go/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/go/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/go/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/go/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/java/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/java/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/java/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/java/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/javascript/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/javascript/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/javascript/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/javascript/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/kotlin/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/kotlin/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/kotlin/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/kotlin/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/python/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/python/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/python/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/python/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/rust/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/rust/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/rust/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/rust/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/typescript/calls.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/typescript/imports.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/typescript/inheritance.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/queries/typescript/symbols.scm` | 0 | 0 | 0.0011 |
| `codeatlas/parsing/treesitter.py` | 10 | 4 | 0.0024 |
| `codeatlas/parsing/worker.py` | 17 | 6 | 0.0025 |
| `codeatlas/py.typed` | 0 | 0 | 0.0011 |
| `codeatlas/resolve/__init__.py` | 0 | 0 | 0.0011 |
| `codeatlas/resolve/cfamily.py` | 4 | 1 | 0.0012 |
| `codeatlas/resolve/common.py` | 6 | 13 | 0.0063 |
| `codeatlas/resolve/context.py` | 8 | 12 | 0.0082 |
| `codeatlas/resolve/golang.py` | 4 | 1 | 0.0012 |
| `codeatlas/resolve/jvm.py` | 3 | 1 | 0.0012 |
| `codeatlas/resolve/python.py` | 8 | 1 | 0.0012 |
| `codeatlas/resolve/registry.py` | 13 | 3 | 0.0014 |
| `codeatlas/resolve/rustlang.py` | 3 | 1 | 0.0012 |
| `codeatlas/resolve/typescript.py` | 8 | 1 | 0.0012 |
| `codeatlas/search/__init__.py` | 0 | 1 | 0.0012 |
| `codeatlas/search/embeddings.py` | 11 | 9 | 0.0033 |
| `codeatlas/search/refs.py` | 4 | 3 | 0.0015 |
| `codeatlas/search/semantic.py` | 10 | 7 | 0.0020 |
| `codeatlas/search/service.py` | 19 | 11 | 0.0024 |
| `codeatlas/search/vectors.py` | 14 | 3 | 0.0015 |
| `codeatlas/server/__init__.py` | 0 | 1 | 0.0012 |
| `codeatlas/server/app.py` | 28 | 11 | 0.0041 |
| `codeatlas/server/git_service.py` | 10 | 2 | 0.0013 |
| `codeatlas/server/models/__init__.py` | 0 | 1 | 0.0013 |
| `codeatlas/server/models/ai.py` | 5 | 9 | 0.0037 |
| `codeatlas/server/models/common.py` | 4 | 49 | 0.0371 |
| `codeatlas/server/models/events.py` | 5 | 4 | 0.0015 |
| `codeatlas/server/models/export.py` | 9 | 3 | 0.0016 |
| `codeatlas/server/models/git.py` | 4 | 2 | 0.0014 |
| `codeatlas/server/models/graph.py` | 4 | 9 | 0.0049 |
| `codeatlas/server/models/impact.py` | 4 | 2 | 0.0014 |
| `codeatlas/server/models/learning.py` | 6 | 13 | 0.0042 |
| `codeatlas/server/models/overview.py` | 4 | 8 | 0.0023 |
| `codeatlas/server/models/repos.py` | 6 | 5 | 0.0024 |
| `codeatlas/server/models/search.py` | 4 | 2 | 0.0014 |
| `codeatlas/server/models/settings.py` | 5 | 4 | 0.0017 |
| `codeatlas/server/models/source.py` | 4 | 2 | 0.0014 |
| `codeatlas/server/models/symbols.py` | 3 | 2 | 0.0014 |
| `codeatlas/server/problems.py` | 5 | 14 | 0.0049 |
| `codeatlas/server/routers/__init__.py` | 0 | 1 | 0.0013 |
| `codeatlas/server/routers/ai.py` | 19 | 2 | 0.0014 |
| `codeatlas/server/routers/export.py` | 7 | 1 | 0.0013 |
| `codeatlas/server/routers/graph.py` | 15 | 1 | 0.0013 |
| `codeatlas/server/routers/learning.py` | 15 | 1 | 0.0013 |
| `codeatlas/server/routers/meta.py` | 18 | 1 | 0.0013 |
| `codeatlas/server/routers/overview.py` | 15 | 1 | 0.0013 |
| `codeatlas/server/routers/params.py` | 6 | 10 | 0.0023 |
| `codeatlas/server/routers/repos.py` | 25 | 1 | 0.0013 |
| `codeatlas/server/routers/search.py` | 11 | 1 | 0.0013 |
| `codeatlas/server/routers/source.py` | 9 | 1 | 0.0013 |
| `codeatlas/server/security.py` | 8 | 11 | 0.0036 |
| `codeatlas/server/services.py` | 18 | 12 | 0.0027 |
| `codeatlas/server/source_service.py` | 18 | 4 | 0.0018 |
| `codeatlas/store/__init__.py` | 0 | 19 | 0.0034 |
| `codeatlas/store/app_store.py` | 11 | 27 | 0.0054 |
| `codeatlas/store/db.py` | 3 | 4 | 0.0079 |
| `codeatlas/store/fts.py` | 7 | 3 | 0.0017 |
| `codeatlas/store/index_store.py` | 14 | 25 | 0.0070 |
| `codeatlas/store/migrations/app/0001_init.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/app/0002_ai.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/app/0003_provider_consents.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/app/0004_embedding_consent.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/app/0005_run_process_tree_rss.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/index/0001_init.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/index/0002_resolve_deps.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/index/0003_provider_text.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/index/0004_saved_answer_provenance.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrations/index/0005_gemini_embedding_inputs.sql` | 0 | 0 | 0.0011 |
| `codeatlas/store/migrator.py` | 8 | 4 | 0.0043 |
| `docs/BENCHMARK_RESULTS.md` | 0 | 0 | 0.0011 |
| `docs/DESIGN_DECISIONS.md` | 0 | 0 | 0.0011 |
| `docs/TEST_VALIDATION.md` | 0 | 0 | 0.0011 |
| `e2e/.gitignore` | 0 | 0 | 0.0011 |
| `e2e/package.json` | 0 | 0 | 0.0011 |
| `e2e/playwright.config.ts` | 3 | 0 | 0.0011 |
| `e2e/pnpm-lock.yaml` | 0 | 0 | 0.0011 |
| `e2e/support/env.ts` | 4 | 4 | 0.0044 |
| `e2e/support/global-setup.ts` | 4 | 0 | 0.0011 |
| `e2e/support/global-teardown.ts` | 2 | 0 | 0.0011 |
| `e2e/support/serve.py` | 4 | 0 | 0.0011 |
| `e2e/tests/graph.spec.ts` | 2 | 0 | 0.0011 |
| `e2e/tests/phase2.spec.ts` | 3 | 0 | 0.0011 |
| `e2e/tests/real-backend.spec.ts` | 5 | 0 | 0.0011 |
| `e2e/tests/smoke.spec.ts` | 1 | 0 | 0.0011 |
| `e2e/tests/step5.spec.ts` | 1 | 0 | 0.0011 |
| `e2e/tests/teardown.spec.ts` | 6 | 0 | 0.0011 |
| `e2e/tsconfig.json` | 0 | 0 | 0.0011 |
| `evals/.gitkeep` | 0 | 0 | 0.0011 |
| `evals/README.md` | 0 | 0 | 0.0011 |
| `evals/__init__.py` | 0 | 1 | 0.0012 |
| `evals/ai/questions.json` | 0 | 0 | 0.0011 |
| `evals/common.py` | 20 | 6 | 0.0065 |
| `evals/fixtures/c/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/c/include/api.h` | 1 | 1 | 0.0016 |
| `evals/fixtures/c/include/base.h` | 0 | 1 | 0.0032 |
| `evals/fixtures/c/include/left.h` | 1 | 2 | 0.0090 |
| `evals/fixtures/c/include/middle.h` | 1 | 1 | 0.0024 |
| `evals/fixtures/c/include/right.h` | 1 | 1 | 0.0087 |
| `evals/fixtures/c/src/leaf.c` | 2 | 0 | 0.0011 |
| `evals/fixtures/c/src/malformed.c` | 0 | 0 | 0.0011 |
| `evals/fixtures/c/src/rival.c` | 0 | 0 | 0.0011 |
| `evals/fixtures/cpp/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/cpp/include/api.hpp` | 1 | 1 | 0.0016 |
| `evals/fixtures/cpp/include/base.hpp` | 0 | 1 | 0.0032 |
| `evals/fixtures/cpp/include/middle.hpp` | 1 | 1 | 0.0024 |
| `evals/fixtures/cpp/include/rival.hpp` | 0 | 1 | 0.0016 |
| `evals/fixtures/cpp/src/leaf.cpp` | 2 | 0 | 0.0011 |
| `evals/fixtures/cpp/src/malformed.cpp` | 0 | 0 | 0.0011 |
| `evals/fixtures/go/api/api.go` | 1 | 1 | 0.0016 |
| `evals/fixtures/go/base/base.go` | 0 | 1 | 0.0032 |
| `evals/fixtures/go/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/go/go.mod` | 0 | 0 | 0.0011 |
| `evals/fixtures/go/leaf/leaf.go` | 2 | 0 | 0.0011 |
| `evals/fixtures/go/malformed/broken.go` | 0 | 0 | 0.0011 |
| `evals/fixtures/go/middle/middle.go` | 1 | 1 | 0.0024 |
| `evals/fixtures/go/rival/rival.go` | 0 | 1 | 0.0016 |
| `evals/fixtures/java/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/java/fixture/api/Public.java` | 0 | 2 | 0.0020 |
| `evals/fixtures/java/fixture/base/Base.java` | 0 | 0 | 0.0011 |
| `evals/fixtures/java/fixture/broken/Intact.java` | 0 | 0 | 0.0011 |
| `evals/fixtures/java/fixture/leaf/Leaf.java` | 2 | 0 | 0.0011 |
| `evals/fixtures/java/fixture/middle/Middle.java` | 0 | 0 | 0.0011 |
| `evals/fixtures/java/fixture/rival/Rival.java` | 0 | 1 | 0.0016 |
| `evals/fixtures/javascript/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/javascript/lib/api/index.js` | 1 | 1 | 0.0016 |
| `evals/fixtures/javascript/lib/base.js` | 0 | 1 | 0.0032 |
| `evals/fixtures/javascript/lib/malformed.js` | 0 | 0 | 0.0011 |
| `evals/fixtures/javascript/lib/middle.js` | 1 | 1 | 0.0024 |
| `evals/fixtures/javascript/lib/rival.js` | 0 | 1 | 0.0016 |
| `evals/fixtures/javascript/lib/use.js` | 2 | 0 | 0.0011 |
| `evals/fixtures/javascript/package.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/kotlin/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/kotlin/src/api/Public.kt` | 0 | 0 | 0.0011 |
| `evals/fixtures/kotlin/src/base/Base.kt` | 0 | 0 | 0.0011 |
| `evals/fixtures/kotlin/src/leaf/Leaf.kt` | 2 | 0 | 0.0011 |
| `evals/fixtures/kotlin/src/malformed/Broken.kt` | 0 | 0 | 0.0011 |
| `evals/fixtures/kotlin/src/middle/Middle.kt` | 0 | 0 | 0.0011 |
| `evals/fixtures/kotlin/src/rival/Rival.kt` | 0 | 1 | 0.0016 |
| `evals/fixtures/label_changes.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/python/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/python/pkg/__init__.py` | 0 | 1 | 0.0014 |
| `evals/fixtures/python/pkg/api.py` | 1 | 1 | 0.0014 |
| `evals/fixtures/python/pkg/base.py` | 0 | 1 | 0.0030 |
| `evals/fixtures/python/pkg/malformed.py` | 0 | 0 | 0.0011 |
| `evals/fixtures/python/pkg/middle.py` | 1 | 1 | 0.0023 |
| `evals/fixtures/python/pkg/rival.py` | 0 | 1 | 0.0014 |
| `evals/fixtures/python/pkg/use.py` | 3 | 0 | 0.0011 |
| `evals/fixtures/ruff.toml` | 0 | 0 | 0.0011 |
| `evals/fixtures/rust/Cargo.toml` | 0 | 0 | 0.0011 |
| `evals/fixtures/rust/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/rust/src/api.rs` | 1 | 2 | 0.0019 |
| `evals/fixtures/rust/src/base.rs` | 0 | 2 | 0.0038 |
| `evals/fixtures/rust/src/leaf.rs` | 2 | 1 | 0.0013 |
| `evals/fixtures/rust/src/lib.rs` | 6 | 1 | 0.0017 |
| `evals/fixtures/rust/src/malformed.rs` | 0 | 1 | 0.0013 |
| `evals/fixtures/rust/src/middle.rs` | 1 | 2 | 0.0029 |
| `evals/fixtures/rust/src/rival.rs` | 0 | 1 | 0.0013 |
| `evals/fixtures/typescript/expected.json` | 0 | 0 | 0.0011 |
| `evals/fixtures/typescript/lib/api/index.ts` | 1 | 1 | 0.0016 |
| `evals/fixtures/typescript/lib/base.ts` | 0 | 1 | 0.0032 |
| `evals/fixtures/typescript/lib/malformed.ts` | 0 | 0 | 0.0011 |
| `evals/fixtures/typescript/lib/middle.ts` | 1 | 1 | 0.0024 |
| `evals/fixtures/typescript/lib/rival.ts` | 0 | 1 | 0.0016 |
| `evals/fixtures/typescript/lib/use.ts` | 2 | 0 | 0.0011 |
| `evals/retrieval/dev.json` | 0 | 0 | 0.0011 |
| `evals/retrieval/repos.lock.json` | 0 | 0 | 0.0011 |
| `evals/retrieval/test.json` | 0 | 0 | 0.0011 |
| `evals/run_ai.py` | 8 | 1 | 0.0012 |
| `evals/run_impact.py` | 6 | 1 | 0.0012 |
| `evals/run_retrieval.py` | 8 | 1 | 0.0012 |
| `evals/run_static.py` | 4 | 1 | 0.0012 |
| `evals/test_evals.py` | 13 | 0 | 0.0011 |
| `examples/.gitkeep` | 0 | 0 | 0.0011 |
| `frontend/.gitignore` | 0 | 0 | 0.0011 |
| `frontend/.oxlintrc.json` | 0 | 0 | 0.0011 |
| `frontend/API_REQUESTS.md` | 0 | 0 | 0.0011 |
| `frontend/components.json` | 0 | 0 | 0.0011 |
| `frontend/index.html` | 0 | 0 | 0.0011 |
| `frontend/package.json` | 0 | 0 | 0.0011 |
| `frontend/playwright.config.ts` | 1 | 0 | 0.0011 |
| `frontend/pnpm-lock.yaml` | 0 | 0 | 0.0011 |
| `frontend/public/favicon.svg` | 0 | 0 | 0.0011 |
| `frontend/src/App.test.tsx` | 7 | 0 | 0.0011 |
| `frontend/src/App.tsx` | 24 | 4 | 0.0022 |
| `frontend/src/api/client.ts` | 4 | 13 | 0.0055 |
| `frontend/src/api/openapi.json` | 0 | 0 | 0.0011 |
| `frontend/src/api/reachability.ts` | 0 | 5 | 0.0071 |
| `frontend/src/api/schema.d.ts` | 0 | 3 | 0.0252 |
| `frontend/src/api/sse.test.ts` | 2 | 0 | 0.0011 |
| `frontend/src/api/sse.ts` | 2 | 4 | 0.0025 |
| `frontend/src/api/types.ts` | 1 | 34 | 0.0264 |
| `frontend/src/components/ui/badge.tsx` | 3 | 0 | 0.0011 |
| `frontend/src/components/ui/button.tsx` | 3 | 0 | 0.0011 |
| `frontend/src/components/ui/card.tsx` | 2 | 0 | 0.0011 |
| `frontend/src/components/ui/skeleton.tsx` | 1 | 1 | 0.0017 |
| `frontend/src/features/ai.tsx` | 15 | 2 | 0.0013 |
| `frontend/src/features/code-editor.tsx` | 9 | 1 | 0.0013 |
| `frontend/src/features/common.ts` | 0 | 18 | 0.0068 |
| `frontend/src/features/consent.ts` | 3 | 5 | 0.0018 |
| `frontend/src/features/graph-canvas.tsx` | 8 | 1 | 0.0012 |
| `frontend/src/features/graph-data.ts` | 1 | 6 | 0.0027 |
| `frontend/src/features/graphs.tsx` | 13 | 3 | 0.0015 |
| `frontend/src/features/insights.tsx` | 11 | 1 | 0.0012 |
| `frontend/src/features/interpretation.tsx` | 7 | 2 | 0.0013 |
| `frontend/src/features/lane-b.test.tsx` | 5 | 0 | 0.0011 |
| `frontend/src/features/learning.tsx` | 10 | 1 | 0.0012 |
| `frontend/src/features/navigation.ts` | 3 | 5 | 0.0017 |
| `frontend/src/features/overview.tsx` | 14 | 1 | 0.0012 |
| `frontend/src/features/queries.ts` | 4 | 10 | 0.0037 |
| `frontend/src/features/repositories.tsx` | 12 | 3 | 0.0014 |
| `frontend/src/features/request-errors.ts` | 2 | 4 | 0.0024 |
| `frontend/src/features/request-toasts.tsx` | 5 | 1 | 0.0012 |
| `frontend/src/features/search.tsx` | 10 | 1 | 0.0012 |
| `frontend/src/features/semantic-notice.tsx` | 3 | 4 | 0.0015 |
| `frontend/src/features/semantic-state.ts` | 4 | 5 | 0.0020 |
| `frontend/src/features/server-banner.tsx` | 4 | 1 | 0.0012 |
| `frontend/src/features/source.tsx` | 10 | 1 | 0.0012 |
| `frontend/src/features/ui.test.tsx` | 7 | 0 | 0.0011 |
| `frontend/src/features/ui.tsx` | 9 | 14 | 0.0038 |
| `frontend/src/index.css` | 0 | 0 | 0.0011 |
| `frontend/src/lib/utils.ts` | 1 | 0 | 0.0011 |
| `frontend/src/main.tsx` | 6 | 0 | 0.0011 |
| `frontend/src/mocks/browser.ts` | 2 | 0 | 0.0011 |
| `frontend/src/mocks/fixtures/ai.ts` | 2 | 5 | 0.0031 |
| `frontend/src/mocks/fixtures/base.ts` | 1 | 12 | 0.0077 |
| `frontend/src/mocks/fixtures/exports.ts` | 5 | 1 | 0.0015 |
| `frontend/src/mocks/fixtures/graph.ts` | 3 | 4 | 0.0023 |
| `frontend/src/mocks/fixtures/insights.ts` | 3 | 5 | 0.0026 |
| `frontend/src/mocks/fixtures/learning.ts` | 4 | 2 | 0.0017 |
| `frontend/src/mocks/fixtures/meta.ts` | 2 | 3 | 0.0017 |
| `frontend/src/mocks/fixtures/repos.ts` | 2 | 2 | 0.0016 |
| `frontend/src/mocks/fixtures/search.ts` | 3 | 1 | 0.0015 |
| `frontend/src/mocks/fixtures/source.ts` | 2 | 2 | 0.0019 |
| `frontend/src/mocks/handlers.test.ts` | 6 | 0 | 0.0011 |
| `frontend/src/mocks/handlers.ts` | 12 | 4 | 0.0047 |
| `frontend/src/mocks/node.ts` | 2 | 4 | 0.0023 |
| `frontend/src/step5-contract.test.tsx` | 12 | 0 | 0.0011 |
| `frontend/src/step5.test.tsx` | 11 | 0 | 0.0011 |
| `frontend/src/test/setup.ts` | 5 | 0 | 0.0011 |
| `frontend/src/vite-env.d.ts` | 0 | 0 | 0.0011 |
| `frontend/tests/workspace.spec.ts` | 2 | 0 | 0.0011 |
| `frontend/tsconfig.app.json` | 0 | 0 | 0.0011 |
| `frontend/tsconfig.json` | 0 | 0 | 0.0011 |
| `frontend/tsconfig.node.json` | 0 | 0 | 0.0011 |
| `frontend/vite.config.ts` | 5 | 1 | 0.0020 |
| `frontend/vitest.config.ts` | 2 | 0 | 0.0011 |
| `pyproject.toml` | 0 | 0 | 0.0011 |
| `scripts/dev.sh` | 0 | 0 | 0.0011 |
| `scripts/export_openapi.py` | 6 | 0 | 0.0011 |
| `scripts/gen_api.sh` | 0 | 0 | 0.0011 |
| `scripts/measure_index_rss.py` | 15 | 0 | 0.0011 |
| `tests/conftest.py` | 13 | 9 | 0.0021 |
| `tests/fixtures/.gitkeep` | 0 | 0 | 0.0011 |
| `tests/fixtures/README.md` | 0 | 0 | 0.0011 |
| `tests/fixtures/import_cycles/python/client.py` | 1 | 0 | 0.0011 |
| `tests/fixtures/import_cycles/python/flasklike/__init__.py` | 2 | 4 | 0.0156 |
| `tests/fixtures/import_cycles/python/flasklike/helpers.py` | 1 | 1 | 0.0044 |
| `tests/fixtures/import_cycles/python/flasklike/stars.py` | 1 | 1 | 0.0077 |
| `tests/fixtures/import_cycles/python/flasklike/views.py` | 2 | 1 | 0.0077 |
| `tests/fixtures/import_cycles/typescript/barrel.ts` | 2 | 2 | 0.0047 |
| `tests/fixtures/import_cycles/typescript/client.js` | 1 | 0 | 0.0011 |
| `tests/fixtures/import_cycles/typescript/leaf.ts` | 0 | 1 | 0.0031 |
| `tests/fixtures/import_cycles/typescript/local.ts` | 1 | 1 | 0.0038 |
| `tests/fixtures/import_cycles/typescript/second.ts` | 2 | 2 | 0.0063 |
| `tests/fixtures/repos/cppgeo/CMakeLists.txt` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/cppgeo/main.cpp` | 2 | 0 | 0.0011 |
| `tests/fixtures/repos/cppgeo/shape.cpp` | 1 | 0 | 0.0011 |
| `tests/fixtures/repos/cppgeo/shape.hpp` | 0 | 2 | 0.0030 |
| `tests/fixtures/repos/cutil/Makefile` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/cutil/include/mathx.h` | 0 | 2 | 0.0030 |
| `tests/fixtures/repos/cutil/src/main.c` | 2 | 0 | 0.0011 |
| `tests/fixtures/repos/cutil/src/mathx.c` | 1 | 0 | 0.0011 |
| `tests/fixtures/repos/goapi/go.mod` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/goapi/main.go` | 3 | 0 | 0.0011 |
| `tests/fixtures/repos/goapi/store/store.go` | 0 | 1 | 0.0020 |
| `tests/fixtures/repos/goapi/store/store_test.go` | 1 | 0 | 0.0011 |
| `tests/fixtures/repos/javalib/pom.xml` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/javalib/src/main/java/com/acme/App.java` | 1 | 0 | 0.0011 |
| `tests/fixtures/repos/javalib/src/main/java/com/acme/util/BaseGreeter.java` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/javalib/src/main/java/com/acme/util/Greeter.java` | 0 | 2 | 0.0030 |
| `tests/fixtures/repos/javalib/src/main/java/com/acme/util/Named.java` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/javalib/src/main/java/com/acme/web/HelloController.java` | 3 | 0 | 0.0011 |
| `tests/fixtures/repos/javalib/src/test/java/com/acme/util/GreeterTest.java` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/ktapp/build.gradle.kts` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/ktapp/src/main/kotlin/com/acme/Main.kt` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/ktapp/src/main/kotlin/com/acme/Repo.kt` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/.env.example` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/.github/workflows/ci.yml` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/.gitignore` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/Dockerfile` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/README.md` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/pyproject.toml` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/scripts/deploy` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/shop/__init__.py` | 1 | 1 | 0.0019 |
| `tests/fixtures/repos/pyshop/shop/api.py` | 2 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/shop/cli.py` | 1 | 0 | 0.0011 |
| `tests/fixtures/repos/pyshop/shop/models.py` | 0 | 2 | 0.0036 |
| `tests/fixtures/repos/pyshop/shop/pricing.py` | 0 | 2 | 0.0029 |
| `tests/fixtures/repos/pyshop/shop/services.py` | 4 | 2 | 0.0030 |
| `tests/fixtures/repos/pyshop/tests/test_pricing.py` | 1 | 0 | 0.0011 |
| `tests/fixtures/repos/rscli/Cargo.toml` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/rscli/build.rs` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/rscli/src/config.rs` | 0 | 1 | 0.0020 |
| `tests/fixtures/repos/rscli/src/main.rs` | 1 | 0 | 0.0011 |
| `tests/fixtures/repos/tsweb/package.json` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/tsweb/src/cart.test.ts` | 1 | 0 | 0.0011 |
| `tests/fixtures/repos/tsweb/src/cart.ts` | 1 | 2 | 0.0025 |
| `tests/fixtures/repos/tsweb/src/index.ts` | 3 | 0 | 0.0011 |
| `tests/fixtures/repos/tsweb/src/lib/format.ts` | 0 | 3 | 0.0052 |
| `tests/fixtures/repos/tsweb/src/lib/index.ts` | 1 | 1 | 0.0032 |
| `tests/fixtures/repos/tsweb/tsconfig.json` | 0 | 0 | 0.0011 |
| `tests/fixtures/repos/tsweb/web/legacy.js` | 1 | 0 | 0.0011 |
| `tests/helpers.py` | 19 | 20 | 0.0046 |
| `tests/test_ai_client.py` | 20 | 0 | 0.0011 |
| `tests/test_ai_providers.py` | 32 | 0 | 0.0011 |
| `tests/test_ai_source_privacy.py` | 2 | 0 | 0.0011 |
| `tests/test_api.py` | 24 | 0 | 0.0011 |
| `tests/test_api_contract.py` | 12 | 0 | 0.0011 |
| `tests/test_ask.py` | 16 | 0 | 0.0011 |
| `tests/test_chunking.py` | 5 | 0 | 0.0011 |
| `tests/test_citations.py` | 6 | 0 | 0.0011 |
| `tests/test_cli.py` | 14 | 0 | 0.0011 |
| `tests/test_config.py` | 3 | 0 | 0.0011 |
| `tests/test_embedding_consent.py` | 8 | 0 | 0.0011 |
| `tests/test_embeddings.py` | 19 | 0 | 0.0011 |
| `tests/test_export.py` | 16 | 0 | 0.0011 |
| `tests/test_git.py` | 20 | 0 | 0.0011 |
| `tests/test_graph.py` | 15 | 0 | 0.0011 |
| `tests/test_hybrid.py` | 11 | 0 | 0.0011 |
| `tests/test_incremental.py` | 14 | 1 | 0.0016 |
| `tests/test_ingest.py` | 14 | 0 | 0.0011 |
| `tests/test_jobs.py` | 27 | 0 | 0.0011 |
| `tests/test_learning.py` | 6 | 0 | 0.0011 |
| `tests/test_learning_path.py` | 11 | 0 | 0.0011 |
| `tests/test_memory_budget.py` | 13 | 0 | 0.0011 |
| `tests/test_migrations.py` | 6 | 0 | 0.0011 |
| `tests/test_models.py` | 11 | 0 | 0.0011 |
| `tests/test_overview.py` | 13 | 0 | 0.0011 |
| `tests/test_parsing.py` | 14 | 0 | 0.0011 |
| `tests/test_redaction.py` | 3 | 0 | 0.0011 |
| `tests/test_repo_rules.py` | 3 | 0 | 0.0011 |
| `tests/test_resolve.py` | 11 | 0 | 0.0011 |
| `tests/test_resolve_regressions.py` | 8 | 0 | 0.0011 |
| `tests/test_search.py` | 7 | 0 | 0.0011 |
| `tests/test_security.py` | 27 | 0 | 0.0011 |
| `tests/test_source_service.py` | 7 | 0 | 0.0011 |
| `uv.lock` | 0 | 0 | 0.0011 |

## External packages

- `@/api`
- `@base-ui/react`
- `@codemirror/language`
- `@codemirror/language-data`
- `@codemirror/state`
- `@codemirror/view`
- `@fontsource-variable/inter`
- `@lezer/highlight`
- `@playwright/test`
- `@tailwindcss/vite`
- `@tanstack/react-query`
- `@testing-library/jest-dom`
- `@testing-library/react`
- `@testing-library/user-event`
- `@types/cytoscape-dagre`
- `@types/cytoscape-fcose`
- `@types/node`
- `@types/react`
- `@types/react-dom`
- `@vitejs/plugin-react`
- `__future__`
- `api`
- `argparse`
- `ast`
- `asyncio`
- `builtins`
- `child_process`
- `class-variance-authority`
- `click`
- `cn`
- `codemirror`
- `collections`
- `concurrent`
- `contextlib`
- `crypto`
- `cytoscape`
- `cytoscape-dagre`
- `cytoscape-fcose`
- `dataclasses`
- `datetime`
- `enum`
- `errno`
- `express`
- `fastapi`
- `fastembed`
- `fcntl`
- `fmt`
- `fnmatch`
- `fs`
- `functools`
- `github.com/go-chi/chi/v5`
- `google`
- `google-genai`
- `hashlib`
- `heapq`
- `hmac`
- `html`
- `httpx`
- `importlib`
- `io`
- `iostream`
- `itertools`
- `jsdom`
- `json`
- `keyring`
- `logging`
- `lucide-react`
- `markdown_it`
- `math`
- `msw`
- `multiprocessing`
- `net/http`
- `networkx`
- `numpy`
- `openai`
- `openapi-fetch`
- `openapi-typescript`
- `org.springframework.web.bind.annotation.GetMapping`
- `org.springframework.web.bind.annotation.RestController`
- `os`
- `os`
- `oxlint`
- `path`
- `pathlib`
- `pathspec`
- `platform`
- `posixpath`
- `psutil`
- `pydantic`
- `pydantic-settings`
- `pydantic_settings`
- `pytest`
- `queue`
- `random`
- `re`
- `react`
- `react-dom`
- `react-markdown`
- `rehype-sanitize`
- `requests`
- `resource`
- `runpy`
- `scipy`
- `secrets`
- `select`
- `selectors`
- `serde`
- `shadcn`
- `shlex`
- `shutil`
- `signal`
- `socket`
- `sqlite3`
- `starlette`
- `stat`
- `statistics`
- `stdio.h`
- `subprocess`
- `sys`
- `tailwindcss`
- `tarfile`
- `tempfile`
- `testing`
- `textwrap`
- `threading`
- `time`
- `tomllib`
- `tracemalloc`
- `tree-sitter`
- `tree-sitter-language-pack`
- `tree_sitter`
- `tree_sitter_language_pack`
- `tw-animate-css`
- `typer`
- `types`
- `typescript`
- `typing`
- `url`
- `urllib`
- `uuid`
- `uvicorn`
- `vite`
- `vitest`
- `warnings`
- `webbrowser`

# CodeAtlas evaluations

Run from the CodeAtlas checkout with Python 3.12 and uv. Each command starts a local CodeAtlas server and uses an isolated data directory. The runners need the real CLI and API operations for their phase. The semantic modes also require the local embedding backend to be available.

| Evaluation | Command |
| --- | --- |
| Static analysis | `uv run --frozen python -m evals.run_static` |
| Change impact | `uv run --frozen python -m evals.run_impact` |
| Retrieval development | `uv run --frozen python -m evals.run_retrieval --split dev` |
| Retrieval held-out test | `uv run --frozen python -m evals.run_retrieval --split test` |
| Dataset and runner tests | `uv run --frozen python -m pytest evals/test_evals.py` |

Reports and per-case observations go to [benchmarks/results](../benchmarks/results/). A runner error exits nonzero before publishing a report. Commit results from a clean CodeAtlas checkout so the recorded Git commit identifies the measured code.

## Static and impact labels

The fixtures cover the Deep and Standard languages in SPEC §6, including JavaScript, C, and Kotlin. Each `expected.json` contains independently authored declarations, file-level imports, calls, inheritance, and five impact targets. Fixture notes explain constructs such as Go embedding, Rust supertraits, and Java's public subclass facade. C's cycle uses guarded reciprocal includes. The other languages use recursive call pairs. Each malformed file has a complete declaration before the damaged portion.

Static scoring uses `codeatlas export REPO_ID --kind normalized --format json`. It matches named declarations by path, qualified name, kind, and one-based start line. Synthetic modules, constants, and local variables are outside the declaration score. Edge identity includes type, source, destination, and confidence. Repeated identical exported edges count once toward precision and recall. Unresolved rate uses all exported rows of that edge type. A missing denominator appears as a dash in Markdown and as null in JSON.

Impact uses the HTTP endpoint with depth 5 and minimum inferred confidence. The direct and transitive sets are scored separately against the labels. A symbol's source-file importers participate in the traversal, and a cycle never places the original target in its own impact set. Discrepancies in JSON include the reported dependency reason, an expected path missing from the export, or a depth or target mismatch, as applicable.

## Retrieval labels

The [commit pins](retrieval/repos.lock.json) specify the exact Flask, HTTPX, Zod, and Cobra snapshots. Each question has one or more evidence entries with a repo-relative path, a qualified declaration name, and a one-based source line. Labels were checked against the pinned source bodies. The archives are downloaded over HTTPS to temporary storage and read as data. Each import is a source snapshot without Git history.

The [dev split](retrieval/dev.json) has 10 questions per repository and is the only split used for tuning. The held-out split has 5 per repository. Run it after choosing and recording the configuration using dev results. The held-out command uses a separate report path and refuses to replace an existing report.

Scores are macro-averaged over questions for each search mode. File relevance matches the path. Symbol relevance matches the qualified symbol in that file or a returned line range that covers its labelled declaration. Each result can satisfy at most one new label at each relevance level. Duplicate hits occupy rank positions. Precision@K divides by K, including when fewer results are returned. MRR uses the first relevant result even when it is beyond rank 10. Latency is measured end to end on the first page using nearest-rank p50 and p95.

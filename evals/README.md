# CodeAtlas evaluations

Run from the CodeAtlas checkout with Python 3.12 and uv. Each command starts a local CodeAtlas server with an isolated data directory. Results and their reading are in [docs/BENCHMARK_RESULTS.md](../docs/BENCHMARK_RESULTS.md).

| Evaluation | Command |
| --- | --- |
| Static analysis | `uv run --frozen python -m evals.run_static` |
| Change impact | `uv run --frozen python -m evals.run_impact` |
| Retrieval development | `uv run --frozen python -m evals.run_retrieval --split dev` |
| Retrieval held-out test, once | `uv run --frozen python -m evals.run_retrieval --split test` |
| AI answers (needs `GEMINI_API_KEY` or `GROQ_API_KEY`) | `uv run --frozen python -m evals.run_ai` |
| Dataset and runner tests | `uv run --frozen pytest evals` (part of `make check`) |

`uv run codeatlas eval static|impact|retrieval|ai` starts the same runners. They belong to the source checkout, not to the installed package.

Each report is a pair in [benchmarks/results](../benchmarks/results/): the raw observations as JSON and a summary as Markdown. Both state the command, the pinned inputs with hashes, the environment, the commit and a hash of the product source, so a run on uncommitted code can be recognised. A report without these is refused. `--out` writes elsewhere. A runner error exits nonzero and writes nothing.

The runners use the `codeatlas` command next to their own Python, not the first one on `PATH`. Source archives and the embedding model (about 610 MB) are downloaded once to `~/.cache/codeatlas-evals` (`CODEATLAS_EVAL_CACHE`). Static and impact runs need neither.

## Static and impact labels

The fixtures cover the Deep and Standard languages in SPEC §6, including JavaScript, C, and Kotlin. Each `expected.json` contains independently authored declarations, file-level imports, calls, inheritance, and five impact targets. Fixture notes explain constructs such as Go embedding, Rust supertraits, and Java's public subclass facade. C's cycle uses guarded reciprocal includes. The other languages use recursive call pairs. Each malformed file has a complete declaration before the damaged portion. No fixture labels an `implements` edge, so that edge type is not evaluated.

Static scoring uses `codeatlas export REPO_ID --kind normalized --format json`. It matches named declarations by path, qualified name, kind, and one-based start line. Synthetic modules, constants, and local variables are outside the declaration score. Qualified names compare equal whether `.` or `::` separates their components (SPEC §6.3). The file path at the start of a C or C++ name, and the paths in `imports` edges, must match exactly.

Edges are scored twice:

- **Target match:** source and destination are right. The confidence is ignored, so this counts resolution errors only.
- **Full match:** the confidence is right as well. A right target with another confidence is one false positive and one false negative, and is listed separately as a confidence disagreement.

Repeated identical exported edges count once toward precision and recall. Unresolved rate uses all exported rows of that edge type. A missing denominator appears as a dash in Markdown and as null in JSON.

Impact uses the HTTP endpoint with depth 5 and minimum inferred confidence. The direct and transitive sets are scored separately against the labels. A symbol's source-file importers participate in the traversal, and a cycle never places the original target in its own impact set. The labels count dependants of the target itself. CodeAtlas also counts dependants of the target's members, such as a caller of a method when the target is the class or its file. Those are scored as false positives, and the report names this cause.

### Label changes after the first run

SPEC §18.1 asks for this list. All 13 changes were made in Step 7, and [label_changes.json](fixtures/label_changes.json) holds them with the original values. Imports, inheritance, declarations and impact targets are unchanged.

| Fixture | Call | Before | After | Reason |
| --- | --- | --- | --- | --- |
| java | `Leaf.run` → `Leaf.local` | inferred | confirmed | SPEC §6.4: a call to a method of the enclosing class with one candidate |
| java | `Leaf.cycleA` → `Leaf.cycleB` | inferred | confirmed | same |
| java | `Leaf.cycleB` → `Leaf.cycleA` | inferred | confirmed | same |
| java | `Leaf.run` → `shared()` | `Rival.shared`, inferred | `Base.shared`, confirmed | The label was wrong. `Leaf` inherits `shared()` from `Base`, and a method that is a member of the class shadows a static import of the same name (Java Language Specification §6.4.1). The call goes to a resolved superclass with one candidate, which §6.4 makes confirmed |
| kotlin | `Leaf.run` → `Leaf.local` | inferred | confirmed | SPEC §6.4, as for Java |
| kotlin | `Leaf.cycleA` → `Leaf.cycleB` | inferred | confirmed | same |
| kotlin | `Leaf.cycleB` → `Leaf.cycleA` | inferred | confirmed | same |
| c | `leaf.c::read_leaf` → `leaf.c::shared` | inferred | confirmed | General rule of SPEC §6.4: one candidate, found through file scope. The C rule "inferred" is about calls among included files |
| c | `rival.c::read_rival` → `rival.c::shared` | inferred | confirmed | same |
| cpp | `base::Base::work` → `base::shared` | inferred | confirmed | General rule of SPEC §6.4, as for C: one candidate, found through the namespace in the same file. The C++ rule "inferred" is about calls among included files. Decided by the owner |
| cpp | `Leaf::run` → `Leaf::local` | inferred | confirmed | same rule, found through the class |
| cpp | `Leaf::cycleA` → `Leaf::cycleB` | inferred | confirmed | same |
| cpp | `Leaf::cycleB` → `Leaf::cycleA` | inferred | confirmed | same |

The tool already produced all 13 results before the labels changed, so the changes raise the score. The static runner therefore scores both label sets on the same exports, and the report shows them side by side:

| All edges, F1 | Original labels | Current labels |
| --- | ---: | ---: |
| Target match | 0.918 | 0.926 |
| Full match | 0.797 | 0.909 |

Left as they were:

- **C++, a function of an included file** (`other::shared()`) stays `inferred`, as SPEC §6.4 says. The tool agrees.
- **Kotlin, a function imported under an alias** (`other()`) stays `inferred`, although the tool says `confirmed`: SPEC §6.4 makes all calls outside the class inferred.

## Retrieval labels

The [commit pins](retrieval/repos.lock.json) specify the exact Flask, HTTPX, Zod, and Cobra snapshots. Each question has one or more evidence entries with a repo-relative path, a qualified declaration name, and a one-based source line. Labels were checked against the pinned source bodies. The archives are downloaded over HTTPS and read as data. Each import is a source snapshot without Git history.

The [dev split](retrieval/dev.json) has 10 questions per repository and is the only split used for choosing a configuration. The held-out split has 5 per repository. Its command takes the best mode from `retrieval-dev.json`, runs only that mode, and refuses to run again once a report exists.

The best mode has the highest mean of MRR and Recall@10 over file and symbol relevance. Modes within 0.005 are tied, and the simpler one wins. This rule was fixed before the first run.

Every result page must come from the complete mode. The runner checks the signals and the embedding model that the search reports, and stops if one is missing, for example because the query could not be embedded and hybrid search fell back to keywords. Incomplete embeddings of a repository also stop the run. The signals, the model and any notice are stored with each query.

Scores are macro-averaged over questions for each search mode. File relevance matches the path. Symbol relevance matches the qualified symbol in that file or a returned line range that covers its labelled declaration. Each result can satisfy at most one new label at each relevance level. Duplicate hits occupy rank positions. Precision@K divides by K, including when fewer results are returned. MRR uses the first relevant result even when it is beyond rank 10. Latency is measured end to end on the first page using nearest-rank p50 and p95, after one unscored query per mode and repository that loads the model, the vectors and the graph.

## AI questions

[ai/questions.json](ai/questions.json) has 20 answerable questions (the odd-numbered ones of the dev split) and 5 about features that do not exist in the repositories. The runner asks each once through `POST /ask` with the cache off and stores the complete answers.

- **Citation validity:** claim citations that point to an excerpt the model was given, as a share of those and the removed ones. Removed ids are counted once per answer.
- **Unsupported-claim rate:** repository claims that cite an unknown excerpt, as a share of all repository claims. Claims without a citation (unverified) and claims that name an identifier missing from the cited lines (weakly supported) are counted separately.
- **Evidence sent, evidence cited:** whether a labelled declaration is in an excerpt, and in a citation.
- **Correctness is LLM-judged.** A second model compares each answer with a reference answer. If both keys are set, the judge is the other provider's model. The references were drafted by a coding agent from the pinned source. SPEC §18.5 also asks for a manual spot check of 10 answers. The owner's verdicts are in [docs/BENCHMARK_RESULTS.md](../docs/BENCHMARK_RESULTS.md#manual-spot-check).

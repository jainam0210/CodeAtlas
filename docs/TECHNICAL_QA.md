# Interview guide

Questions someone might ask about CodeAtlas, with answers that cite the code and measured numbers. Every number is from [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md), measured on one laptop with the conditions given there, unless it is marked *unverified*, which means no raw output was kept.

[Overview](#overview) · [Parsing and resolution](#parsing-and-resolution) · [Indexing](#indexing) · [Graphs and impact](#graphs-and-impact) · [Search](#search) · [AI](#ai) · [Security and privacy](#security-and-privacy) · [Backend, frontend and database](#backend-frontend-and-database) · [Testing and evaluation](#testing-and-evaluation) · [What went wrong](#what-went-wrong) · [Limits and next steps](#limits-and-next-steps)

## Overview

### 1. What is CodeAtlas, in a minute?
A local tool for understanding an unfamiliar repository. It parses the code, resolves imports and calls into a graph, and offers search, impact analysis, a learning path and AI answers with citations. It runs on your machine, never executes the repository, and marks how sure it is of each relationship.

### 2. Why build it when IDEs and AI assistants exist?
An IDE answers "where is this defined" while you edit. An assistant answers in prose, often without showing what it rests on. CodeAtlas is for the step before: what the parts are, what depends on what, and where to start reading, with evidence for each statement. It also works without any AI.

### 3. Walk me through the architecture.
One FastAPI process serves a JSON API and a React app. A job queue runs a pipeline that writes one SQLite database per repository: discover, parse, Git, resolve, analyze, chunk, embed. All pages read from that database. The AI layer is an optional consumer of search. See [ARCHITECTURE.md](ARCHITECTURE.md).

### 4. Why a monolith?
One user on one machine. A queue service or a graph database would add things to install and to fail. The boundaries are packages, and the only other processes are parse workers and Git, each there for isolation.

### 5. What was the hardest part?
Keeping an incremental refresh equal to a full rebuild. A change in one file can alter the meaning of names in files that did not change, through several re-exports. The answer is recorded lookups plus a test of the invariant (question 14).

## Parsing and resolution

### 6. Why `ast` for Python and tree-sitter for the rest?
`ast` is exact and in the standard library, but it rejects a file with one syntax error. tree-sitter recovers and covers many languages with one API. A broken Python file falls back to tree-sitter and is marked `partial` (`codeatlas/parsing/python_ast.py`).

### 7. Why not language servers?
They would be more precise, but several run build scripts or need installed dependencies. That is executing untrusted code. Precision was traded for safety, and the confidence labels show where it costs something.

### 8. What do `confirmed`, `inferred` and `unresolved` mean?
`confirmed`: scopes and imports lead to one definition. `inferred`: a heuristic, such as the only method with that name. `unresolved`: the code does not settle it, with a reason and candidates. The rule is to prefer an honest `unresolved` to an arbitrary edge.

### 9. How is `self.save()` resolved?
Find the enclosing class, then walk its bases in C3 order and take the first that defines `save`. If a base is outside the repository, it may define the method itself, so classes after it are only `inferred` (`walk_mro` in `codeatlas/resolve/common.py`).

### 10. How do you handle a parameter that shadows an import?
Names are looked up in the innermost scope that binds them, and a parameter is a binding. The call becomes `unresolved`, even if a unique function of that name exists. That loses some lucky guesses, such as pytest fixtures, and avoids confirmed errors.

### 11. How accurate is it?
On nine small fixtures with 115 labelled edges: F1 0.926 for the target and 0.909 for target and confidence. Thirteen labels were corrected after the first run and all 13 favoured the tool, so the original labels are reported too: 0.918 and 0.797. Inheritance is weakest at 0.750. The fixtures are adversarial and small, so this is not an estimate for real projects.

### 12. Where does it fail?
C++ inheritance across namespaces, Kotlin `typealias` bases, aliased Rust imports and code after a syntax error, for example. The report lists each error, and [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md#known-limitations-after-review) lists cases that the fixtures do not cover.

## Indexing

### 13. What happens on a refresh?
Files are hashed and only changed ones are parsed. Their old rows are removed, and they are resolved again together with the files that depend on them. For one edited file without embeddings that took 0.25 s for httpx (115 files), 0.41 s for Poetry (860) and 4.26 s for Django (5,413), as medians of three runs.

### 14. How do you know which unchanged files to resolve again?
Every lookup into repository-wide state is stored as a hashed key, including lookups that found nothing. When a file changes, files that recorded a key it provided before or provides now are resolved again. A hash collision only adds work. `tests/test_incremental.py` applies random edits and compares the result with a full rebuild.

### 15. What if the process is killed during indexing?
Reading and parsing come first and change nothing. All writes are one `BEGIN IMMEDIATE` transaction, so SQLite rolls back and the old index stays. The run's lock file is free again, which marks the run as dead without a restart (`codeatlas/indexing/locks.py`).

### 16. What does one big transaction cost?
Other writers to that database, such as learning progress, wait for up to 60 s and can fail on a very large repository. Readers are unaffected, thanks to WAL. Partial indexes were the worse problem.

### 17. Why is embedding slow, and what did you do about it?
It is a transformer on a CPU. A full index with embeddings took 4 minutes for httpx, 14.5 for Poetry and 2 h 51 min for Django (one run), and more than 99% of that is embedding. It runs after the repository is ready, commits in small batches and skips content that already has a vector. One edited file in httpx took 0.84 s in total.

### 18. How is memory bounded?
Chunks are cut at 512 tokens, the model gets one at a time, 16 are held in memory, and the onnxruntime arena is off. Peak RSS of the full runs with embeddings was 1,155 to 1,426 MiB. Matrices above 256 MB are memory-mapped, and caches have budgets.

### 19. Why separate processes for parsing?
A thread stuck in native code cannot be stopped in Python. The parent kills a worker that exceeds its limit and starts another (`codeatlas/parsing/worker.py`).

## Graphs and impact

### 20. Why NetworkX and not a graph database?
The graph fits in memory and the algorithms are there. It is built once per index revision and cached under a 512 MB budget.

### 21. How does impact analysis work?
A breadth-first walk backwards over dependencies. The score is confidence weight × 0.7^(depth−1) × edge type weight. Direct dependants reached a precision of 0.707 and recall of 0.983 on 45 targets; transitive ones 0.804 and 0.932.

### 22. Why is precision only 0.707?
33 of the 34 false positives, direct and transitive, depend on a *member* of the target, such as a caller of a method when the target is its class. CodeAtlas counts those on purpose, and the labels do not. The labels were kept and the number reported as it is.

### 23. How did you choose the weights?
By judgement, and the docs say so. They order the list and never remove a result.

### 24. Why keep co-change separate?
It is correlation. Two files edited together may share no dependency. Mixed into one score, the reader could not tell which kind of evidence it is.

### 25. How are layers detected?
From directory names, with the evidence shown. A lower layer that imports a higher one is an "observation", because the names may simply mean something else in that project.

## Search

### 26. Which search modes are there, and which is the default?
Keyword (FTS5 bm25), symbol, semantic, hybrid (rank fusion) and hybrid with graph neighbours. The default is semantic, chosen by measurement.

### 27. Why did hybrid lose?
On 40 dev questions the means were semantic 0.567, hybrid 0.497, graph 0.481 and keyword 0.218. The questions are whole sentences, for which keyword ranking is weak, and fusion gives it the same vote. Early UI mock-ups had assumed `hybrid_graph` as the default. For identifier queries, which were not measured, the result may be different.

### 28. How did you avoid overfitting that choice?
The rule, the highest mean of four metrics, was written down before the run. No constant was tuned. The 20 held-out questions were run once for the winner only, and the runner refuses a second run. They gave file Recall@10 of 0.950 and MRR of 0.607.

### 29. Why exact vector search?
It is a matrix product with nothing to tune, and it finds the true nearest vectors. Django, the largest repository measured, has 53,119 vectors. An approximate index would be justified at a much larger scale.

### 30. Why reciprocal rank fusion?
bm25 and cosine scores are not comparable, and ranks are. It has one constant, the usual 60.

### 31. How are chunks made?
One per symbol where possible, with the path and qualified name in front, else overlapping windows. Symbols on one line are cut by column, because a minified file once stored its line once for each function.

## AI

### 32. How do you stop the model from inventing things?
You cannot fully. It gets numbered excerpts and must return claims with citations. Code then checks that each excerpt exists and contains the identifiers named. What fails is labelled, and if nothing survives the answer is "insufficient evidence" (`codeatlas/ai/citations.py`).

### 33. Does it work?
Partly. Of 25 questions, 8 failed at the provider. In the other 17, all 27 citations were valid, none of 23 claims was unsupported, and all 4 unanswerable questions that got a reply were declined. But an LLM judge rated 6 of 13 answers correct, 3 partly and 4 incorrect. Valid citations did not mean right answers.

### 34. Do you trust an LLM judge?
Only as a labelled indicator. The owner checked 10 of the answers by hand and agreed on 8. In the other two the judge was more generous, because it saw the reference and not the sources.

### 35. What happens when the context is too large?
Budgets are set per provider and model. The least relevant excerpts are dropped until the request fits. After a 413, the limit in the provider's message is used for up to two smaller attempts, and then there is a clear error (`codeatlas/ai/budget.py`).

### 36. How is streaming combined with structured output?
The model streams JSON, and an incremental parser shows the summary text as it arrives (`codeatlas/ai/stream_json.py`). Validation runs on the complete answer, and the final event replaces the draft. The summary is labelled "unchecked".

### 37. How do you test AI features without a provider?
With a deterministic mock provider that can be selected only when an environment variable is set, and with recording transports for the real adapters. The demo images in the README use the mock and say so.

## Security and privacy

### 38. How can a repository attack you without being executed?
Through tools that read it. Git config can name programs to run, for pagers, hooks, filters and signature checks. Symlinks can point outside. Huge files can exhaust memory. Markdown can contain scripts, and comments can address the model. Each has a control, listed in [ARCHITECTURE.md](ARCHITECTURE.md#security-boundaries).

### 39. Give an example of something the security tests found.
A repository's own config with `log.showSignature=true` and `gpg.program=<script>` ran that script when `git log` met a signed commit. The sandbox flags in the specification did not cover it. Only local imports were exposed, because a clone does not copy the remote's config.

### 40. Why is localhost not safe enough?
Any website can make your browser send requests to `127.0.0.1`. The server validates Host against DNS rebinding, sends no CORS headers and needs a session cookie. Cookies are shared between ports, so a second value in the page's session storage is required too (`codeatlas/server/security.py`).

### 41. What leaves the machine?
Without AI: the clone and the one-time model download. With AI and consent: the question, redacted excerpts and facts for the feature used. With Gemini embeddings, which need a separate grant: every chunk except those of secret files, redacted, and each semantic query. Free tiers may use the data, and the consent dialog says so for Gemini.

### 42. Why check consent when sending and not when the job starts?
An embedding job can run for hours. Checked at the start, it would keep sending after consent was revoked. That was a review finding.

## Backend, frontend and database

### 43. Why one database per repository?
Deleting a repository is removing a directory, one write lock does not block the others, and damage stays contained.

### 44. How do frontend and backend stay in step?
OpenAPI is generated from the Pydantic models and TypeScript types from OpenAPI. `make check` fails if the committed files differ. The contract was frozen at a tag, and changes since then only add.

### 45. How does the browser see progress?
The pipeline writes to the job's row, and an SSE endpoint polls it every 250 ms. A reload continues from the stored state. Ask also streams, over `POST` with fetch, because `EventSource` cannot send a body.

### 46. How are caches kept correct after a delete and reimport?
Each index has a random generation id in every cache key. Path, revision and row ids all repeat after a reimport, and the old vectors were once returned for the new repository.

## Testing and evaluation

### 47. What kinds of tests are there?
Unit and API tests in pytest, a randomized incremental-equals-full test, a security suite with a hostile repository, component tests in Vitest, Playwright on mocks and on the real server, and evaluations against labelled data.

### 48. How do you know that the tests test anything?
They were audited by mutation: break the code on purpose and see whether the test fails. [TEST_VALIDATION.md](TEST_VALIDATION.md) lists each fault, the weak tests, and the result after they were strengthened.

## What went wrong

### 49. Tell me about a bug that blocked everything.
Importing Flask failed at 0 of 236 files with a `RecursionError`. Flask's package and modules re-export from each other. Bindings were memoized per file, and a lookup inside that computation started again with an empty visited set, so it never ended. Names are now resolved one at a time with the visited path, and a key in progress returns `unresolved: import cycle`. The second fault was that one exception failed the whole index; now it costs one file. **Lesson:** handle cycles in the data structure, not with a depth limit, and isolate failures.

### 50. Tell me about a performance failure.
The server grew to about 5.9 GB while two repositories were indexed, and the system killed it (*unverified* figure from [ISSUES.md](ISSUES.md)). Attention memory grows with the square of the input length, the model accepted 8,192 tokens, and inputs were padded in batches. Larger batches were not even faster: on real chunks, single inputs took half the time, because there was no padding (*unverified*). Inputs are now capped, batches are one, and one job runs at a time across processes. **Lesson:** measure memory per phase, and test the budget.

### 51. What did the independent review find?
76 findings, 20 of them High, in code whose tests were green. Examples: impact analysis looped forever on a two-file import cycle; an interrupted refresh could lose symbols permanently; consent to chat also allowed bulk embedding; interview prompts restored secrets that excerpts had masked. All are fixed, most with named regression tests ([REVIEW.md](REVIEW.md)). **Lesson:** green tests show what you thought of. The worst bugs were between components that were each correct.

### 52. What did the test audit find?
Tests that passed with the feature broken. One checked that jobs run one at a time, but the queue had a single worker, so removing the lock changed nothing. Nine cases for path traversal accepted an empty 200 on two routes. A test of the embedding limits replaced the function that applied them. **Lesson:** a test you have never seen fail is a hope.

### 53. What did the evaluation get wrong?
Citation validity was 100%, which looks excellent. Reading 10 answers showed that 7 cited documentation and 4 nothing else, although the questions were about code. Those were exactly the seven that were not fully correct. In all seven the right code was missing from the excerpts, so it is a retrieval problem that the metric could not see. **Lesson:** look at outputs before trusting a metric.

### 54. Anything that had quietly stopped working?
Yes. Release preparation turned up a second Playwright suite that neither `make e2e` nor CI ran. One of its three tests failed, because AI had since become opt-in and an export file name had changed. The suite now runs with the others. **Lesson:** a test that is not in CI is not a test.

### 55. Which decision would you change?
One candidate is the order of work on retrieval. Fusion and graph neighbours were built before there was an evaluation, and then lost to their simplest part. With the questions first, the effort could have gone into which chunks to prefer.

## Limits and next steps

### 56. What are the main limitations?
- Static analysis misses dynamic behaviour.
- Embedding is slow on a CPU.
- Ask too often relies on documentation.
- Generated copies without a marker, such as Zod's `deno/lib`, take up results.
- The evaluation sets are small, and everything was measured on one laptop that was not idle.

### 57. What would you do next?
Prefer code over documentation in the Ask context for questions about code, and detect generated mirrors. Both are planned and not implemented. Then measure identifier queries, other embedding models, and whether `semantic` gives better answers than `hybrid_graph`.

### 58. Would it scale to a team or a monorepo?
Not as it is. Sessions, consent and locks assume one user. Django, with 5,413 files, indexes in 30.58 s without embeddings, but its embeddings take hours. A shared deployment would need accounts, a GPU or hosted embeddings, and a different consent model.

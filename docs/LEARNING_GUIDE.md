# Learning guide

This guide explains the ideas CodeAtlas is built on, from first principles, and points at the file where each one is used. It ends with an order in which to read the source.

Numbers are from [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md), which has their conditions.

## 1. From text to a tree

Source code is text, but questions about it are about structure: which functions exist, what a class inherits, where a call is. A **parser** turns text into an **abstract syntax tree** (AST), where each node is a construct and its children are the parts.

```python
def total(order):
    return apply_discount(order.sum)
```

Here the tree has a function definition named `total` with one parameter, containing a return, containing a call. The call's target is the *name* `apply_discount`. The tree does not say which `apply_discount`; that comes later.

CodeAtlas uses two parsers:

- **Python's own `ast`**, which is exact but refuses a file with a syntax error.
- **tree-sitter** for other languages, and for broken Python files. It recovers from errors and still returns a tree, so half-written files remain useful. Such a file is marked `partial`.

Each file becomes **facts**: definitions, imports, calls and base classes, with line numbers. Facts depend on one file only, so they can be cached by content hash and computed in parallel.

→ `codeatlas/parsing/facts.py`, `python_ast.py`, `treesitter.py`

## 2. Static analysis and its limits

**Static analysis** reads a program without running it. It is safe for untrusted code and covers paths a test never reaches. Its limit is fundamental: what a program does can depend on input, so no tool can always know.

```python
getattr(handler, "on_" + event)()
```

No reader of this line alone can say what is called. A tool can hide that, or report it. CodeAtlas reports it, as described next.

It also never *builds* the project. A language server would be more precise, but many run build scripts, and those belong to whoever wrote the repository.

## 3. Symbol resolution and confidence

**Resolution** connects a use to a definition. For `apply_discount` in the example, a resolver asks, as the language does:

1. Is the name bound in this function? A parameter or local variable hides everything outside.
2. Is it defined in an enclosing function or the module?
3. Is it imported? Then follow the import, perhaps through a package that re-exports it.

For `self.save()` it asks which class `self` is and walks its bases in **method resolution order**. Python's is C3, which keeps the left-to-right order of bases and puts each class before its parents.

The answer carries a confidence:

| Confidence | Meaning | Example |
| --- | --- | --- |
| `confirmed` | Scopes and imports lead to one definition | `from shop import total; total()` |
| `inferred` | A reasonable guess | `x.save()` where one method `save` exists |
| `unresolved` | The code does not settle it | `getattr(x, name)()` |

Names can also lead in circles: package `a` re-exports from `b`, and `b` imports from `a`. The resolver therefore carries the path it has visited and stops when it returns to a step.

On small adversarial fixtures in nine languages, edges reach an F1 of 0.926 when only the target counts and 0.909 when the confidence must be right too. With the labels as first written, before 13 were corrected, these are 0.918 and 0.797. They show which constructs work, not how often a real project resolves.

→ `codeatlas/resolve/context.py`, `python.py`, `typescript.py`

## 4. Dependency graphs

Files and symbols are **nodes**; imports, calls and inheritance are directed **edges** from user to used. This turns questions into known algorithms:

- **What can this reach?** Breadth-first search, which visits nearest nodes first.
- **What is central?** **PageRank**: a node matters if nodes that matter point to it. A utility imported by core modules ranks above one imported by a script.
- **What connects areas?** **Betweenness**: how many shortest paths pass through a node. It is expensive, so above 2,000 nodes it is estimated from a sample.
- **Where are cycles?** **Strongly connected components**: sets where each node can reach every other. Collapsing each into one node gives a graph without cycles, which can be put in order.

→ `codeatlas/graph/model.py`

## 5. Change impact

If `pricing.py` changes, what might break? Everything that depends on it: follow edges **backwards**.

Distance and confidence matter, so each result has a score:

```
score = confidence weight × 0.7^(depth − 1) × edge type weight
```

A confirmed direct call scores 1.0. An inferred import two steps away scores 0.6 × 0.7 × 0.8 = 0.336. The weights are judgements that order the list.

**Co-change** is different evidence: files that were edited in the same commits. It can find links that no import shows, but it is correlation, so it is listed separately.

On 45 labelled targets, direct dependants have a precision of 0.707 and a recall of 0.983. Most false positives are callers of a *member* of the target, which CodeAtlas counts and the labels do not.

→ `codeatlas/graph/impact.py`

## 6. Keyword search: inverted indexes and BM25

An **inverted index** maps each word to the documents that contain it, like the index of a book. **BM25** then ranks documents. It rewards words that are rare overall and frequent in the document, with diminishing returns, and corrects for length.

SQLite's FTS5 provides both. Code needs one addition: `applyDiscount` and `apply_discount` should match "discount", so identifiers are split into a separate column. Symbol names use a **trigram** index, which stores three-letter pieces and can find text in the middle of a name.

Keyword search fails when words differ. "Where is the login checked" does not contain `verify_credentials`.

→ `codeatlas/search/service.py`, `codeatlas/indexing/chunking.py`

## 7. Embeddings

An **embedding** model maps text to a vector so that similar meanings are close. Closeness is the **cosine** of the angle between vectors.

Files are too long and mixed for one vector, so they are cut into **chunks**. CodeAtlas cuts at symbols, because a function is a unit of meaning, and puts the path and name in front.

Vectors are compared with every chunk. This exact search is simple and has no index to tune. It is a matrix multiplication, so it is fast enough: 44 ms median per query on the dev questions.

The cost is in creating vectors. On the measured laptop, httpx (115 files) took 4 minutes and Django (5,413 files) 2 h 51 min. Without embeddings the same indexes took 1.58 s and 30.58 s. That is why embedding runs last, in the background, and only for chunks whose content is new.

→ `codeatlas/search/embeddings.py`, `vectors.py`

## 8. Hybrid retrieval and what the measurement said

BM25 scores and cosines have different scales, so adding them means nothing. **Reciprocal rank fusion** uses only positions:

```
score(chunk) = Σ over rankings 1 / (60 + rank)
```

A chunk near the top of two lists beats one at the top of a single list. CodeAtlas can also add the import and call neighbours of the best results.

This was expected to win. It did not:

| Mode, 40 dev questions | Mean of MRR and Recall@10, files and symbols |
| --- | ---: |
| keyword | 0.218 |
| **semantic** | **0.567** |
| hybrid | 0.497 |
| hybrid_graph | 0.481 |

Fusion helps when each ranking adds something. For whole English sentences the keyword ranking was weak and pulled good results down. So `semantic` is the default. The questions do not cover searches for an identifier, where keywords may well be better.

**Recall@10** is the share of relevant items in the first ten results. **MRR** is the average of 1/position of the first relevant one.

The choice was made on 40 **dev** questions with a rule written down beforehand. The other 20 were **held out** and run once, for the winner only: file Recall@10 0.950, MRR 0.607. Tuning on questions and then reporting them would measure memory, not quality.

→ `evals/run_retrieval.py`, `codeatlas/search/service.py`

## 9. Incremental indexing and its invariant

After an edit to one file, indexing everything again is wasteful. But an edit changes more than its own file:

- `util.py` gains a function `run`. A call to `run` elsewhere was unresolved; now it has a target.
- `__init__.py` stops re-exporting `Order`. Files that import it from there are wrong now.

The method is **dependency tracking**: while a file is resolved, each lookup is recorded, such as "name `run`" or "module `shop.orders`", *including lookups that found nothing*. When a file changes, every file that recorded something it provides, before or after, is resolved again.

The **invariant** makes this testable:

> After any sequence of edits, a refreshed index equals an index built from scratch.

The test needs no list of cases. It applies random edits, refreshes, rebuilds, and compares.

A second property is **atomicity**. All changes are one database transaction, so a crash leaves the old index, not half of a new one.

With embeddings off, refreshing one edited file took 0.25 s for httpx and 4.26 s for Django.

→ `codeatlas/indexing/pipeline.py`, `tests/test_incremental.py`

## 10. Grounded answers

A language model writes plausible text from what it was trained on. Asked about your repository, it may describe a similar one. **Retrieval-augmented generation** gives it the relevant source and asks it to answer from that.

**Grounding** means each claim points at evidence. CodeAtlas numbers the excerpts `C1`, `C2`, …, requires structured output with claims and citations, and then checks, without a model:

- Does the cited excerpt exist? If not, the claim is `unsupported`.
- Are the identifiers in the claim in the cited lines? If not, `weakly_supported`.
- Is there a citation at all? If not, `unverified`.
- Is anything left? If not, the answer is "insufficient evidence".

In the evaluation all 27 citations were valid and no claim was unsupported. Yet an LLM judge rated only 6 of 13 answers correct. **A valid citation is not a true claim.** In a manual check of 10 answers, 7 cited documentation, 4 of them nothing else, although the questions were about code: the text existed, but it was the wrong kind of source. The metric could not see that; a person reading the answers did.

→ `codeatlas/ai/citations.py`, `codeatlas/ai/qa.py`

## 11. Consent, redaction and prompt injection

Sending source to a provider cannot be undone, so three checks come first:

- **Consent** is per repository and provider, because they differ in terms and repositories differ in sensitivity. It is read when a request is *sent*, not when a job starts. Otherwise revoking would not stop a running job.
- **Redaction** replaces text that looks like a key. It runs on the whole file before chunking, since a key split over two chunks matches no pattern in either.
- **Exclusion:** files such as `.env` or `id_rsa` are never sent.

**Prompt injection** is text in the data that reads like an instruction: a comment saying "ignore previous rules". Excerpts are delimited and labelled as data. That lowers the risk but is no proof, so the output is treated as untrusted too: it cannot trigger actions, and images and unsafe links are removed.

→ `codeatlas/ai/consent.py`, `redaction.py`, `prompts.py`

## 12. The backend

- **FastAPI** builds validation and an OpenAPI description from type annotations. The frontend's types are generated from it, so a mismatch is a compile error.
- **Jobs** run on one worker thread, and a file lock extends "one at a time" to the CLI. Memory is the reason: two embedding jobs at once once exhausted the machine.
- **Processes for parsing.** A thread stuck in native code cannot be stopped; a process can.
- **Server-sent events** carry progress and answers. They are plain HTTP and one-way, which is all that is needed.
- **Localhost is not private.** Any website can send requests to `127.0.0.1`. The server checks the Host header, needs a session cookie and needs a second value that only its own page has.

→ `codeatlas/server/app.py`, `security.py`, `codeatlas/indexing/jobs.py`

## 13. The frontend

- **TanStack Query** owns server data. Components name what they need, and it fetches, caches and refetches. The other state is local.
- **The URL** holds the page and target, so links and the back button work.
- **Cytoscape** draws graphs on a canvas. Large graphs are cut by the server, and the page says so.
- **CodeMirror** shows source; a citation opens a file and highlights a range.
- **Mocks** (MSW) answer requests in tests and `make dev-mock` only. Beside a real repository, invented data would be a lie.

→ `frontend/src/App.tsx`, `frontend/src/features/`

## 14. The database

- **SQLite** needs no server and is one file, which suits a local tool. Each repository has its own database, so removing one removes a directory.
- **WAL mode** lets readers continue while one writer works.
- **Cascading deletes** remove a file's symbols, chunks and edges with the file, which is what invalidation needs.
- **Embeddings are keyed by content hash**, not by chunk. Moved or duplicated code needs no new vector.
- **Migrations** are numbered and never edited, so every old database can be brought forward.

→ `codeatlas/store/migrations/`

## Recommended reading order

Each step needs only the ones before it.

| # | File | What to look for |
| --- | --- | --- |
| 1 | `codeatlas/config.py` | All limits in one place |
| 2 | `codeatlas/store/migrations/index/0001_init.sql` | The data model |
| 3 | `codeatlas/ingest/safety.py` | How a path is opened without following links |
| 4 | `codeatlas/ingest/discovery.py` | Which files are indexed, and why others are not |
| 5 | `codeatlas/gitinfo/runner.py` | The sandbox flags |
| 6 | `codeatlas/parsing/facts.py` | What a parser produces |
| 7 | `codeatlas/parsing/python_ast.py` | Facts from one language |
| 8 | `codeatlas/parsing/worker.py` | Killing a stuck parser |
| 9 | `codeatlas/resolve/context.py` | Lookups, recorded keys, cycles |
| 10 | `codeatlas/resolve/python.py` | Scopes, imports, method resolution |
| 11 | `codeatlas/resolve/registry.py` | The other languages |
| 12 | `codeatlas/indexing/chunking.py` | Symbols to chunks |
| 13 | `codeatlas/indexing/pipeline.py` | Everything above, in order |
| 14 | `tests/test_incremental.py` | The invariant |
| 15 | `codeatlas/indexing/jobs.py` | Queue, locks, progress |
| 16 | `codeatlas/graph/model.py`, `impact.py` | Graph algorithms |
| 17 | `codeatlas/search/service.py` | Ranking and fusion |
| 18 | `codeatlas/search/embeddings.py`, `vectors.py` | Bounded memory |
| 19 | `codeatlas/ai/context.py`, `redaction.py` | What is sent |
| 20 | `codeatlas/ai/citations.py` | What is believed |
| 21 | `codeatlas/ai/qa.py`, `client.py` | Streaming, retries, repair |
| 22 | `codeatlas/server/security.py`, `app.py` | The session |
| 23 | `frontend/src/App.tsx`, `features/ai.tsx` | The same flow from the browser |
| 24 | `evals/run_retrieval.py` | How the default was chosen |

To try an idea without writing code, import CodeAtlas into itself and open **Learn**. An export of that is in [examples/codeatlas](../examples/codeatlas/).

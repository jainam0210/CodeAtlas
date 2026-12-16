# Benchmark results

Measured on 16 December 2026, on one laptop. Every number here comes from a report in [benchmarks/results](../benchmarks/results/). Each report has its command, pinned inputs, environment and raw observations. Bad results are included, and no resolver or ranking constant was changed after seeing them.

| Evaluation | Headline | Raw output |
| --- | --- | --- |
| Static analysis, 9 languages | Edge F1 0.926 for target match and 0.909 for full match. With the original labels: 0.918 and 0.797. Declaration F1 0.991 | [static.json](../benchmarks/results/static.json) |
| Change impact, 45 targets | Direct dependants: precision 0.707, recall 0.983. Transitive: 0.804, 0.932 | [impact.json](../benchmarks/results/impact.json) |
| Retrieval, held-out, 20 questions | `semantic`: file Recall@10 0.950, MRR 0.607. Symbol Recall@10 0.733, MRR 0.439 | [retrieval-test.json](../benchmarks/results/retrieval-test.json) |
| Full index without embeddings | httpx 1.58 s, poetry 4.49 s, django 30.58 s | [small](../benchmarks/results/indexing-small.json), [medium](../benchmarks/results/indexing-medium.json), [large](../benchmarks/results/indexing-large.json) |
| Full index with local embeddings | httpx 4 min, poetry 14.5 min, django 2 h 51 min | same files |
| AI answers, 25 questions | 8 failed at the provider. 27 of 27 citations valid, 0 of 23 claims unsupported, 4 of 4 unanswerable questions declined. **LLM-judged:** 6 of 13 answers correct | [ai.json](../benchmarks/results/ai.json) |

## Environment

| | |
| --- | --- |
| CPU | Intel Core Ultra 7 155H, 22 logical CPUs, `powersave` governor, on mains power |
| RAM | 15,556,407,296 bytes (14.5 GiB), 5 to 6 GiB available at the start of the runs |
| OS | Linux 7.0.0-48-generic, x86_64, glibc 2.43 |
| Python, SQLite | 3.12.11, 3.50.4 |
| Packages | fastembed 0.9.1, onnxruntime 1.32.0, numpy 2.5.5, networkx 3.7, tree-sitter 0.27.0, tree-sitter-language-pack 0.13.0, psutil 7.2.2 |
| Embedding model | `jinaai/jina-embeddings-v2-base-code`, revision `516f4baf13dec4ddddda8631e019b5737c8bc250`, on the CPU |
| CodeAtlas | commit `08e13b51f02c2f4766bc19390830a5e0ca5c7f1b` plus uncommitted changes |

The uncommitted product changes were the `eval` and `bench` commands (`codeatlas/cli.py`), and, from the held-out run on, the new default search mode (`app_store.py`) and a comment (`search/service.py`). None of them changes indexing, resolution or ranking. Each report lists the changed files and a SHA-256 of the product source.

## Datasets

| Use | Data |
| --- | --- |
| Static, impact | Nine small fixture repositories in `evals/fixtures`: Python, TypeScript, JavaScript, Go, Java, Kotlin, Rust, C, C++. 118 declarations, 115 edges and 45 impact targets, labelled independently of the implementation |
| Retrieval | 60 English questions with labelled evidence: 40 dev, 20 held-out. Flask `2c1b30d`, HTTPX `26d48e0`, Zod `e308703`, Cobra `40b5bc1` |
| Indexing | HTTPX `26d48e0` (115 files), Poetry `2950bd6` (860 files), Django `9e7cc2b` (5,413 files) |
| AI answers | 20 questions from the dev split with reference answers, and 5 that the repositories cannot answer |

Full commit hashes are in [repos.lock.json](../evals/retrieval/repos.lock.json). Repositories are downloaded as source archives and only read, never built or run. Metric definitions are in [evals/README.md](../evals/README.md) and [benchmarks/README.md](../benchmarks/README.md).

## Static analysis

Thirteen call labels were changed after the first run, and the tool already agreed with every new value, so the changes raise the score. Both label sets are scored here on the same output. [evals/README.md](../evals/README.md#label-changes-after-the-first-run) gives the reason for each change.

| Edges | Original labels: TP / FP / FN | P | R | F1 | Current labels: TP / FP / FN | P | R | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Target match, all** | 106 / 10 / 9 | 0.914 | 0.922 | **0.918** | 107 / 9 / 8 | 0.922 | 0.930 | **0.926** |
| — imports | 43 / 2 / 1 | 0.956 | 0.977 | 0.966 | 43 / 2 / 1 | 0.956 | 0.977 | 0.966 |
| — calls | 51 / 3 / 5 | 0.944 | 0.911 | 0.927 | 52 / 2 / 4 | 0.963 | 0.929 | 0.945 |
| — inherits | 12 / 5 / 3 | 0.706 | 0.800 | 0.750 | 12 / 5 / 3 | 0.706 | 0.800 | 0.750 |
| **Full match, all** | 92 / 24 / 23 | 0.793 | 0.800 | **0.797** | 105 / 11 / 10 | 0.905 | 0.913 | **0.909** |
| — imports | 43 / 2 / 1 | 0.956 | 0.977 | 0.966 | 43 / 2 / 1 | 0.956 | 0.977 | 0.966 |
| — calls | 38 / 16 / 18 | 0.704 | 0.679 | 0.691 | 51 / 3 / 5 | 0.944 | 0.911 | 0.927 |
| — inherits | 11 / 6 / 4 | 0.647 | 0.733 | 0.688 | 11 / 6 / 4 | 0.647 | 0.733 | 0.688 |

Target match ignores the confidence. Full match needs the right confidence too. Declarations have no changed labels: 116 TP, 0 FP, 2 FN, precision 1.000, recall 0.983, F1 0.991. Results per language and unresolved rates are in [static.md](../benchmarks/results/static.md).

The static run was repeated after the last four label changes (C++). The exported edges were the same. The impact run was not repeated: its C++ label file has changed since, but only in those call confidences, not in the impact targets.

### What is wrong

- **C++:** `Leaf` is reported to inherit from `api` instead of `middle::Middle`. Because of this, inheritance in C++ scores 0.500 on targets and 0.000 on full match. The inheritance of `middle::Middle` has the right target but is only `inferred`.
- **Kotlin:** a function after a syntax error is missed, with its call. A call to a local function is unresolved. A base class behind a `typealias` is not followed. A function imported under an alias is `confirmed`, where SPEC §6.4 says `inferred`.
- **Rust:** `use crate::rival as other` resolves to `lib.rs`. An aliased supertrait and a local function are unresolved. A function before a syntax error is missed.
- **Go:** struct embedding is reported as `inherits`, which the labels do not count as inheritance (two edges).
- **Java:** the call `callbacks[index].getAsInt()` produces no edge, not even an unresolved one.
- **Python:** one extra import edge to `pkg/__init__.py`.

## Change impact

| Dependants | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 58 | 24 | 1 | 0.707 | 0.983 | 0.823 |
| Transitive | 41 | 10 | 3 | 0.804 | 0.932 | 0.863 |

- **False positives:** 33 of 34 are dependants of a member of the target, for example a caller of a method when the target is the class or its file. CodeAtlas counts those and the labels do not. The last one comes from the Rust import error above.
- **False negatives:** all four come from the C++, Kotlin and Rust errors above.
- **Cycle warning:** agrees with the label for 44 of 45 targets. The wrong one is in Rust.

Every discrepancy is listed in [impact.md](../benchmarks/results/impact.md).

## Retrieval

### Dev split: choosing the default (40 questions)

| Mode | File R@5 | File R@10 | File P@5 | File MRR | Symbol R@5 | Symbol R@10 | Symbol P@5 | Symbol MRR | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| keyword | 0.350 | 0.450 | 0.070 | 0.220 | 0.087 | 0.138 | 0.020 | 0.065 | 244 | 370 |
| **semantic** | 0.700 | 0.825 | 0.140 | 0.540 | 0.446 | 0.592 | 0.110 | 0.310 | 44 | 76 |
| hybrid | 0.625 | 0.800 | 0.125 | 0.498 | 0.263 | 0.421 | 0.065 | 0.268 | 298 | 438 |
| hybrid_graph | 0.625 | 0.775 | 0.125 | 0.483 | 0.263 | 0.412 | 0.065 | 0.254 | 315 | 511 |

`semantic` has the best MRR and Recall@10 for files and for symbols, so it is now the default search mode. The rule was fixed before the run: the highest mean of those four numbers (keyword 0.218, semantic 0.567, hybrid 0.497, hybrid_graph 0.481).

- **Fusion lost to its best part.** On these questions, adding keyword and symbol rankings to the semantic one made the results worse, and adding graph neighbours did not help.
- **Precision@5 is low by construction.** Every question has one relevant file, so the best possible file Precision@5 is 0.200.
- **Zod is the hardest repository** in every mode. `semantic` finds a relevant file in the top 10 for 6 of 10 questions there. In the pinned commit, `deno/lib` repeats much of `src`, and 50 of the 100 top-10 results of `semantic` are from `deno`. Only the `src` files are labelled.
- **This measures search ranking, not answer quality.** It is the reason for the search default only. Ask stays on `hybrid_graph` (SPEC §11.4).
- **No page was degraded.** Every query used all signals of its mode and the model above.

### Held-out split (20 questions, one run, `semantic` only)

| Relevance | Recall@5 | Recall@10 | Precision@5 | MRR | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| File | 0.850 | 0.950 | 0.170 | 0.607 | 89 | 108 |
| Symbol | 0.567 | 0.733 | 0.140 | 0.439 | 89 | 108 |

The scores are a little higher than on dev. With 20 questions, one question moves file Recall@10 by 0.05, so this does not show that the held-out questions are easier. One question (`flask-14`) has no relevant file in the top 10. The latency is twice that of the dev run in the same mode. The cause was not investigated.

## Indexing

Each cell is the median, with [minimum, maximum] over the runs.

### Without embeddings (three runs)

The repository is then usable for everything except semantic search.

| Repository | Full index s | 1 file edited s | 10 files s | 100 files s | Peak RSS MiB | Database MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| httpx | 1.58 [1.43, 1.66] | 0.25 [0.16, 0.26] | 0.48 [0.45, 0.49] | 1.44 [1.16, 1.65] | 386 [385, 391] | 7.5 |
| poetry | 4.49 [4.26, 5.04] | 0.41 [0.38, 0.42] | 1.33 [1.32, 1.39] | 2.53 [2.19, 3.15] | 426 [425, 426] | 27.7 |
| django | 30.58 [30.52, 30.97] | 4.26 [4.23, 4.29] | 4.56 [4.53, 4.59] | 12.86 [12.81, 13.11] | 558 [555, 560] | 300.2 |

| Repository | Files | Symbols | Edges | Chunks |
| --- | ---: | ---: | ---: | ---: |
| httpx | 115 | 1,425 | 4,577 | 1,616 |
| poetry | 860 | 3,713 | 20,622 | 4,419 |
| django | 5,413 | 53,162 | 238,698 | 53,139 |

Peak RSS and database size are for the full index. For httpx, editing 100 of 115 files takes about as long as a full index.

### With local embeddings (three runs, django one)

| Repository | Case | Embed phase s | Chunks embedded | Whole job s | Peak RSS MiB | Database MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| httpx | full | 241.74 [234.53, 242.07] | 1,615 | 243.55 [236.21, 243.90] | 1,169 [1,169, 1,171] | 14.7 |
| httpx | 1 file | 0.21 | 1 | 0.84 [0.82, 0.88] | 1,117 [1,117, 1,137] | 14.8 |
| httpx | 10 files | 0.64 [0.63, 0.75] | 10 | 1.23 [1.20, 1.27] | 1,119 [1,119, 1,139] | 15.0 |
| httpx | 100 files | 9.58 [9.37, 10.03] | 99 | 11.21 [10.75, 11.72] | 1,351 [1,342, 1,357] | 16.3 |
| poetry | full | 867.60 [842.84, 876.29] | 4,419 | 871.83 [846.78, 880.18] | 1,155 [1,119, 1,164] | 47.5 |
| poetry | 1 file | 0.31 [0.31, 0.41] | 1 | 1.06 [1.03, 1.13] | 1,135 [1,119, 1,156] | 47.5 |
| poetry | 10 files | 0.52 [0.42, 0.62] | 10 | 1.79 [1.73, 1.99] | 1,138 [1,122, 1,159] | 47.8 |
| poetry | 100 files | 2.80 [2.71, 3.12] | 100 | 5.44 [5.09, 5.53] | 1,390 [1,371, 1,395] | 49.6 |
| django (N=1) | full | 10,206.25 | 53,119 | 10,236.62 | 1,426 | 537.9 |
| django (N=1) | 1 file | 2.80 | 1 | 9.99 | 1,404 | 538.8 |
| django (N=1) | 10 files | 2.81 | 10 | 9.07 | 1,425 | 539.2 |
| django (N=1) | 100 files | 5.82 | 101 | 21.02 | 1,633 | 541.6 |

Embedding is more than 99% of a full index. It runs after the repository is ready, so everything but semantic search can be used meanwhile. For django that wait is almost three hours on this machine.

## AI answers

One run of 25 questions. Gemini `gemini-3.5-flash-lite` (the default model) answered, with the shipped `hybrid_graph` retrieval and no cache.

**Eight of 25 questions got no answer.** Gemini returned 503 (overloaded) for seven and timed out on one, after the product's own retries. Six of the eight are about HTTPX or Flask, whose questions retrieval handles better than Zod's, so the rest is not a fair sample of the 25. The run was not repeated, to stay within 30 questions.

Measured without a model, over the 17 answers:

| Metric | Result |
| --- | --- |
| Citation validity | 1.000 (27 valid, 0 removed) |
| Unsupported claims (cite an unknown excerpt) | 0 of 23 |
| Unverified claims (no citation) | 2 of 23 (0.087) |
| Weakly supported claims (name an identifier missing from the cited lines) | 1 of 23 (0.043) |
| Unanswerable questions declared insufficient | 4 of 4 answered (the fifth failed) |
| Answerable questions declared insufficient | 3 of 13 |
| Labelled evidence among the excerpts sent | 4 of 13 answered, 9 of all 20 answerable |
| Time to the final answer, median [min, max] | 6.7 s [3.1, 37.7] |
| Time to the first text, median [min, max] | 6.5 s [2.4, 36.9] |
| Input tokens, median [min, max] | 10,161 [5,604, 11,478] |
| Output tokens, median [min, max] | 213 [85, 359] |
| Tokens in total, input / output | 168,993 / 3,559 |

**Correctness, LLM-judged.** `openai/gpt-oss-120b` on Groq compared the 13 answers to answerable questions with reference answers. The references were drafted by a coding agent from the source. The owner has since checked 10 of the answers against the sources (see "Manual spot check").

| Verdict (LLM-judged) | Answers |
| --- | ---: |
| Correct | 6 of 13 |
| Partially correct | 3 of 13 |
| Incorrect | 4 of 13 |

- **Valid citations did not mean right answers.** Every citation was valid and no claim was flagged unsupported, yet the judge called two of the cited answers wrong (`zod-05`, `zod-09`). The other two "incorrect" verdicts are questions the model declined (`cobra-01`, `cobra-03`).
- **Retrieval may be the weak point.** When the labelled code was among the excerpts, the judge found all four answers correct. When it was not, two of nine. These counts are small.
- **Ask uses `hybrid_graph`** (SPEC §11.4), which ranked below `semantic` on the dev split. That comparison measured search ranking, not answer quality. Whether `semantic` would give better answers was not measured.

Each answer, its excerpts and the judge's reasons are in [ai.json](../benchmarks/results/ai.json).

### Manual spot check

The owner checked 10 of the 13 answers against the sources, as SPEC §18.5 asks. The two questions that the model declined (`cobra-01`, `cobra-03`) and `flask-07` were left out.

| Question id | Verdict | Note |
| --- | --- | --- |
| flask-01 | correct | matches `wsgi_app` try/finally `ctx.pop` |
| flask-03 | partly correct | correct behaviour from docs; never finds `preprocess_request` |
| httpx-01 | correct | matches `_merge_url` |
| zod-03 | partly correct | cites deno/lib README, misses `invalid_union`/`unionErrors` |
| zod-05 | incorrect | says base schema not parsed; default is parsed with inner type |
| zod-07 | correct | `flatten`/`fieldErrors`/`sub.path[0]` |
| zod-09 | incorrect | concept from ERROR_HANDLING.md, never names `addIssueToContext` |
| cobra-05 | partly correct | misses `updateParentsPflags` (collection step) |
| cobra-07 | partly correct | `ExactArgs` right but cites user guide, not args.go |
| cobra-09 | partly correct | registration right, lookup (`GetFlagCompletionFunc`) missing |

| Verdict on these 10 | Owner | LLM judge |
| --- | ---: | ---: |
| Correct | 3 | 5 |
| Partly correct | 5 | 3 |
| Incorrect | 2 | 2 |

**The owner and the LLM judge agree on 8 of 10.** In the other two (`zod-03`, `cobra-07`) the judge said correct and the owner partly correct, because the answer rests on documentation and not on the code. The judge saw only the answer and the reference, not the sources. With so few answers, this does not measure how reliable the judge is.

### Finding: valid citations to the wrong kind of source

- **Documentation instead of code.** 7 of the 10 spot-checked answers cite documentation (README, user guides, `ERROR_HANDLING.md`), and for 4 of them it is the only source (`zod-03`, `zod-05`, `zod-09`, `cobra-07`). The other three also cite code (`flask-03`, `cobra-05`, `cobra-09`). None of the seven cites the labelled implementation, although the questions ask how or where the code does something. These are exactly the seven answers the owner did not rate correct.
- **The model was not given that code.** In all seven, the labelled implementation was missing from the excerpts. Over the 10 questions, 66 of 114 excerpts were Markdown or reStructuredText files.
- **A generated mirror is indexed twice.** Zod's build script writes `deno/lib` from `src`, and the repository commits the result. Its files have no generated-code marker, so CodeAtlas indexes both copies. The copies take up result and excerpt places. `zod-07` cites both.
- **Citation validity is still 100%,** because the cited text exists and was given to the model. The metric does not see that the grounding is in the wrong kind of source.

**Planned, not implemented:** prefer code chunks over documentation in the Ask context for questions about code locations, and detect generated mirrors as generated files.

## Limitations

- **The laptop was not idle.** A browser and VS Code stayed open. The load average at the start of the runs was between 1.4 and 8.2, partly from the run before.
- **The CPU ran hot.** During the django embedding run it was at about 101 °C with a median core clock of 2.2 GHz, seen by hand and not recorded in the reports. Embedding times on a cooler machine will be shorter.
- **Django with embeddings was run once** instead of three times (SPEC §18.3), because the run takes hours. Its numbers have no spread.
- **The fixtures are small and adversarial.** They show which constructs work, not how often a real project resolves. No fixture labels an `implements` edge, so that type is not evaluated.
- **The retrieval questions are whole sentences.** Searches for an identifier or a few words were not measured. The choice of `semantic` says nothing about them.
- **The held-out split was run for the chosen mode only,** so there is no held-out comparison of the four modes. The other three would have needed the four repositories to be indexed and embedded again, because the runner deletes its indexes.
- **No embedding models were compared.** The results are for the shipped one.
- **The indexed snapshots have no Git history,** so clone time and history analysis are not in the numbers.
- **Memory is a sampled sum.** Shared pages count more than once, and peaks shorter than 50 ms can be missed.
- **Ask often cites documentation instead of the implementation,** and generated mirrors such as Zod's `deno/lib` are indexed beside their source. Citation validity does not show either. See the finding under "AI answers".
- **The spot check covers 10 answers by one person.**
- **AI answers vary.** Each question was asked once. A valid citation shows that the model pointed at an excerpt it was given, not that the claim is true.
- **Older memory, clone and thread figures** in DESIGN_DECISIONS have no raw output. They are marked there as unverified and are not repeated here.

## Reproduction

From the repository root, one command at a time, with nothing else running:

```sh
uv run --frozen python -m evals.run_static
uv run --frozen python -m evals.run_impact
uv run --frozen python -m evals.run_retrieval --split dev
uv run --frozen python -m benchmarks.run_indexing small
uv run --frozen python -m benchmarks.run_indexing medium
uv run --frozen python -m benchmarks.run_indexing large
uv run --frozen python -m evals.run_ai          # needs GEMINI_API_KEY or GROQ_API_KEY
```

The held-out run was `uv run --frozen python -m evals.run_retrieval --split test`. It refuses to run again while its report exists, so that nobody tunes on it.

`uv run codeatlas eval static|impact|retrieval|ai` and `uv run codeatlas bench small|medium|large` start the same runners. `--out DIR` keeps the committed reports. The first run downloads the model (about 610 MB) and the archives to `~/.cache/codeatlas-evals`.

# Indexing benchmark

Run from the repository root, one size at a time, with nothing else running.

```sh
uv run --frozen python -m benchmarks.run_indexing small
uv run --frozen python -m benchmarks.run_indexing medium
uv run --frozen python -m benchmarks.run_indexing large
```

`uv run codeatlas bench small` starts the same runner. `--runs` (default 3) and `--embed-runs` (default 3, and 1 for large) set the repetitions, and `--embed-runs 0` skips the slow part.

The [repository lock](../evals/retrieval/repos.lock.json) pins HTTPX as the small workload, Poetry as medium, and Django as large. The runner imports public, commit-addressed source archives as local directories. There is no Git history in them and no clone time in the measurements.

Every run starts with fresh CodeAtlas data and a private source copy. It measures one full index, then a refresh after editing 1, 10, and 100 files. The edits append a comment, or blank lines where the format has no comments. The files are spread evenly over the sorted paths, Python first. Between the edit cases the original bytes are restored and indexed without timing.

- **Structural series:** embeddings are off. The job ends when the repository is usable for everything but semantic search. Job time is the server's own measurement.
- **Embedding series:** the same jobs with the local embedding model. The embed phase is timed by polling the job every 100 ms, so it is accurate to about that. In the full index it includes loading the model.

Memory is the peak of the summed resident memory of the server and its workers, sampled every 50 ms. The sum counts shared pages more than once, and short peaks between samples can be missed.

Each size writes `indexing-<size>.json` with every run and `indexing-<size>.md` with median, minimum and maximum to [results](results/).

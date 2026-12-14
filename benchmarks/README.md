# Indexing benchmark

Run from the repository root.

```sh
uv run --frozen --with psutil==7.0.0 python -m benchmarks.run_indexing
```

The [repository lock](../evals/retrieval/repos.lock.json) pins HTTPX as the small workload, Poetry as medium, and Django as large. The runner imports public, commit-addressed source archives as local directories. It measures indexing and local file refresh with no Git history or clone time in the measurements.

Each workload has three trials. Every trial starts with fresh CodeAtlas data and a private source copy. The runner measures one full index, then refreshes after editing 1, 10, and 100 eligible files. It selects files deterministically, preferring Python, and appends comments or trailing whitespace. After each edit workload it restores the original bytes. Before measuring the next workload, it performs an untimed refresh to bring the index back to the baseline.

The raw JSON records each run's elapsed time, index job duration when available, sampled peak RSS, database and WAL sizes, file/symbol/edge counts, and edited paths. Wall time includes the request and job-status polling. RSS sums server and worker process RSS at a 10 ms sampling interval. The sum may count shared pages more than once, and peaks between samples may be missed. The Markdown summary reports the median, minimum, and maximum for each case. Both outputs are written to [results](results/) after the full benchmark completes.

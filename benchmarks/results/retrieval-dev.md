# Retrieval evaluation (dev)

Macro-average across questions. Duplicate hits consume a result rank. Latency covers the first HTTP page for each query, after one unscored query per mode and repository.

| Mode | Relevance | Recall@5 | Recall@10 | Precision@5 | MRR | p50 ms | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| keyword | file | 0.350 | 0.450 | 0.070 | 0.220 | 244.2 | 370.1 |
| keyword | symbol | 0.087 | 0.138 | 0.020 | 0.065 | 244.2 | 370.1 |
| semantic | file | 0.700 | 0.825 | 0.140 | 0.540 | 44.0 | 75.7 |
| semantic | symbol | 0.446 | 0.592 | 0.110 | 0.310 | 44.0 | 75.7 |
| hybrid | file | 0.625 | 0.800 | 0.125 | 0.498 | 297.7 | 437.7 |
| hybrid | symbol | 0.263 | 0.421 | 0.065 | 0.268 | 297.7 | 437.7 |
| hybrid_graph | file | 0.625 | 0.775 | 0.125 | 0.483 | 315.3 | 511.0 |
| hybrid_graph | symbol | 0.263 | 0.412 | 0.065 | 0.254 | 315.3 | 511.0 |

## By repository

| Repository, mode | Relevance | Recall@5 | Recall@10 | Precision@5 | MRR | p50 ms | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| flask, keyword | file | 0.400 | 0.500 | 0.080 | 0.247 | 238.3 | 276.0 |
| flask, keyword | symbol | 0.150 | 0.250 | 0.040 | 0.143 | 238.3 | 276.0 |
| flask, semantic | file | 0.700 | 0.800 | 0.140 | 0.485 | 44.1 | 81.9 |
| flask, semantic | symbol | 0.450 | 0.550 | 0.120 | 0.281 | 44.1 | 81.9 |
| flask, hybrid | file | 0.600 | 0.800 | 0.120 | 0.572 | 297.7 | 373.4 |
| flask, hybrid | symbol | 0.300 | 0.500 | 0.080 | 0.351 | 297.7 | 373.4 |
| flask, hybrid_graph | file | 0.600 | 0.800 | 0.120 | 0.572 | 315.9 | 511.0 |
| flask, hybrid_graph | symbol | 0.300 | 0.500 | 0.080 | 0.352 | 315.9 | 511.0 |
| httpx, keyword | file | 0.300 | 0.400 | 0.060 | 0.167 | 244.2 | 405.9 |
| httpx, keyword | symbol | 0.200 | 0.200 | 0.040 | 0.088 | 244.2 | 405.9 |
| httpx, semantic | file | 0.900 | 0.900 | 0.180 | 0.809 | 42.3 | 72.7 |
| httpx, semantic | symbol | 0.650 | 0.800 | 0.160 | 0.558 | 42.3 | 72.7 |
| httpx, hybrid | file | 0.800 | 1.000 | 0.160 | 0.692 | 298.9 | 419.9 |
| httpx, hybrid | symbol | 0.550 | 0.750 | 0.140 | 0.517 | 298.9 | 419.9 |
| httpx, hybrid_graph | file | 0.800 | 1.000 | 0.160 | 0.692 | 301.1 | 459.1 |
| httpx, hybrid_graph | symbol | 0.550 | 0.750 | 0.140 | 0.519 | 301.1 | 459.1 |
| zod, keyword | file | 0.000 | 0.100 | 0.000 | 0.023 | 307.8 | 445.6 |
| zod, keyword | symbol | 0.000 | 0.000 | 0.000 | 0.006 | 307.8 | 445.6 |
| zod, semantic | file | 0.300 | 0.600 | 0.060 | 0.172 | 41.7 | 80.0 |
| zod, semantic | symbol | 0.200 | 0.400 | 0.040 | 0.143 | 41.7 | 80.0 |
| zod, hybrid | file | 0.400 | 0.400 | 0.080 | 0.115 | 327.7 | 534.2 |
| zod, hybrid | symbol | 0.100 | 0.200 | 0.020 | 0.056 | 327.7 | 534.2 |
| zod, hybrid_graph | file | 0.400 | 0.400 | 0.080 | 0.115 | 421.9 | 531.5 |
| zod, hybrid_graph | symbol | 0.100 | 0.200 | 0.020 | 0.056 | 421.9 | 531.5 |
| cobra, keyword | file | 0.700 | 0.800 | 0.140 | 0.445 | 176.6 | 255.5 |
| cobra, keyword | symbol | 0.000 | 0.100 | 0.000 | 0.025 | 176.6 | 255.5 |
| cobra, semantic | file | 0.900 | 1.000 | 0.180 | 0.693 | 42.0 | 74.0 |
| cobra, semantic | symbol | 0.483 | 0.617 | 0.120 | 0.257 | 42.0 | 74.0 |
| cobra, hybrid | file | 0.700 | 1.000 | 0.140 | 0.616 | 244.2 | 357.0 |
| cobra, hybrid | symbol | 0.100 | 0.233 | 0.020 | 0.146 | 244.2 | 357.0 |
| cobra, hybrid_graph | file | 0.700 | 0.900 | 0.140 | 0.554 | 241.4 | 335.4 |
| cobra, hybrid_graph | symbol | 0.100 | 0.200 | 0.020 | 0.089 | 241.4 | 335.4 |

No relevant file in the top 10 (keyword): flask-01, flask-03, flask-06, flask-08, flask-09, httpx-05, httpx-06, httpx-07, httpx-08, httpx-09, httpx-10, zod-01, zod-03, zod-04, zod-05, zod-06, zod-07, zod-08, zod-09, zod-10, cobra-07, cobra-08.

No relevant file in the top 10 (semantic): flask-01, flask-02, httpx-08, zod-01, zod-02, zod-05, zod-09.

No relevant file in the top 10 (hybrid): flask-03, flask-09, zod-04, zod-05, zod-06, zod-08, zod-09, zod-10.

No relevant file in the top 10 (hybrid_graph): flask-03, flask-09, zod-04, zod-05, zod-06, zod-08, zod-09, zod-10, cobra-04.

## Selection

Best mode: **semantic**. Selection score (mean of MRR and Recall@10 over file and symbol relevance): keyword 0.218, semantic 0.567, hybrid 0.497, hybrid_graph 0.481. Differences under 0.005 are ties, and the simpler mode wins.

## Reproduction

```sh
uv run --frozen python -m evals.run_retrieval --split dev
```

Raw observations and metrics are in [retrieval-dev.json](retrieval-dev.json).

### Inputs

- repositories / flask / repo: pallets/flask
- repositories / flask / commit: 2c1b30d0503cfb064f1cb252e6614a06915a362a
- repositories / httpx / repo: encode/httpx
- repositories / httpx / commit: 26d48e0634e6ee9cdc0533996db289ce4b430177
- repositories / zod / repo: colinhacks/zod
- repositories / zod / commit: e30870369d5b8f31ff4d0130d4439fd997deb523
- repositories / cobra / repo: spf13/cobra
- repositories / cobra / commit: 40b5bc1437a564fc795d388b23835e84f54cd1d1
- files / evals/retrieval/repos.lock.json: 68b408d36823f63e9f9815844412db211b80c017ec4ce0d036e1258d68a6b507
- files / evals/retrieval/dev.json: 503635332a065a7062ab10bc2f3732c4d396a6c437202dc7e554fd16e1cc518d
- questions: 40
- embedding model: jinaai/jina-embeddings-v2-base-code
- embedding model revision: 516f4baf13dec4ddddda8631e019b5737c8bc250

### Environment

- recorded at: 2026-12-16T12:03:14.138548+00:00
- cpu: Intel(R) Core(TM) Ultra 7 155H
- logical cpus: 22
- ram bytes: 15556407296
- os: Linux-7.0.0-48-generic-x86_64-with-glibc2.43
- python: 3.12.11
- sqlite: 3.50.4
- packages / fastembed: 0.9.1
- packages / networkx: 3.7
- packages / numpy: 2.5.5
- packages / onnxruntime: 1.32.0
- packages / psutil: 7.2.2
- packages / tree-sitter: 0.27.0
- packages / tree-sitter-language-pack: 0.13.0
- load average at start: [3.9052734375, 3.48095703125, 2.6025390625]
- available ram bytes at start: 6103588864
- codeatlas version: codeatlas 0.1.0
- codeatlas commit: 08e13b51f02c2f4766bc19390830a5e0ca5c7f1b
- codeatlas uncommitted files: ['codeatlas/cli.py']
- codeatlas source sha256: def3413b494828af8237363822af75f2373cbd07b3531e11b00804c2c26ee1f5

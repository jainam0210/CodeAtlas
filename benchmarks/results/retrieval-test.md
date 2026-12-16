# Retrieval evaluation (test)

Macro-average across questions. Duplicate hits consume a result rank. Latency covers the first HTTP page for each query, after one unscored query per mode and repository.

| Mode | Relevance | Recall@5 | Recall@10 | Precision@5 | MRR | p50 ms | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| semantic | file | 0.850 | 0.950 | 0.170 | 0.607 | 88.8 | 108.1 |
| semantic | symbol | 0.567 | 0.733 | 0.140 | 0.439 | 88.8 | 108.1 |

## By repository

| Repository, mode | Relevance | Recall@5 | Recall@10 | Precision@5 | MRR | p50 ms | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| flask, semantic | file | 0.800 | 0.800 | 0.160 | 0.574 | 105.9 | 108.1 |
| flask, semantic | symbol | 0.667 | 0.733 | 0.200 | 0.574 | 105.9 | 108.1 |
| httpx, semantic | file | 0.800 | 1.000 | 0.160 | 0.725 | 95.1 | 103.5 |
| httpx, semantic | symbol | 0.500 | 0.900 | 0.120 | 0.403 | 95.1 | 103.5 |
| zod, semantic | file | 0.800 | 1.000 | 0.160 | 0.495 | 88.8 | 114.0 |
| zod, semantic | symbol | 0.500 | 0.700 | 0.120 | 0.438 | 88.8 | 114.0 |
| cobra, semantic | file | 1.000 | 1.000 | 0.200 | 0.633 | 83.9 | 101.0 |
| cobra, semantic | symbol | 0.600 | 0.600 | 0.120 | 0.341 | 83.9 | 101.0 |

No relevant file in the top 10 (semantic): flask-14.

## Reproduction

```sh
uv run --frozen python -m evals.run_retrieval --split test
```

Raw observations and metrics are in [retrieval-test.json](retrieval-test.json).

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
- files / evals/retrieval/test.json: ee400d3210857c1424b8078663a8eb65b12ea10d92b0658fa427727658cd0621
- questions: 20
- embedding model: jinaai/jina-embeddings-v2-base-code
- embedding model revision: 516f4baf13dec4ddddda8631e019b5737c8bc250

### Environment

- recorded at: 2026-12-16T12:23:36.761222+00:00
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
- load average at start: [1.419921875, 4.8671875, 5.4384765625]
- available ram bytes at start: 5826117632
- codeatlas version: codeatlas 0.1.0
- codeatlas commit: 08e13b51f02c2f4766bc19390830a5e0ca5c7f1b
- codeatlas uncommitted files: ['codeatlas/cli.py', 'codeatlas/search/service.py', 'codeatlas/store/app_store.py']
- codeatlas source sha256: f55e65db12aaec4ca5d8cc4319210c3889182cf6d7ba2b81e953733e4f2890e2

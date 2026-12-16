# Indexing benchmark: medium (python-poetry/poetry)

Each cell is the median, with [minimum, maximum] where runs differ. Job time is measured by the server, wall time by the runner including the request and polling. RSS is the sampled sum over the server and its parse workers, so shared pages count repeatedly. The repositories are snapshots without Git history.

## Structural index, embeddings off (N=3)

| Case | Job s | Wall s | Peak RSS MiB | DB MiB | WAL MiB | Files | Symbols | Edges | Chunks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| full | 4.49 [4.26, 5.04] | 4.56 [4.34, 5.15] | 426 [425, 426] | 27.7 | 0.0 | 860 | 3,713 | 20,622 | 4,419 |
| edit_1 | 0.41 [0.38, 0.42] | 0.46 [0.45, 0.47] | 181 [181, 186] | 27.7 | 0.0 | 860 | 3,713 | 20,622 | 4,419 |
| edit_10 | 1.33 [1.32, 1.39] | 1.41 [1.35, 1.42] | 181 [181, 185] | 28.0 | 0.0 | 860 | 3,713 | 20,622 | 4,428 |
| edit_100 | 2.53 [2.19, 3.15] | 2.63 [2.26, 3.18] | 428 [428, 429] | 29.9 | 0.0 | 860 | 3,713 | 20,622 | 4,507 |

## With local embeddings (N=3)

| Case | Embed phase s | Chunks embedded | Before embed s | Job s | Peak RSS MiB | DB MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| full | 867.60 [842.84, 876.29] | 4,419 | 4.03 [3.99, 4.30] | 871.83 [846.78, 880.18] | 1,155 [1,119, 1,164] | 47.5 |
| edit_1 | 0.31 [0.31, 0.41] | 1 | 0.76 [0.76, 0.80] | 1.06 [1.03, 1.13] | 1,135 [1,119, 1,156] | 47.5 |
| edit_10 | 0.52 [0.42, 0.62] | 10 | 1.40 [1.37, 1.42] | 1.79 [1.73, 1.99] | 1,138 [1,122, 1,159] | 47.8 |
| edit_100 | 2.80 [2.71, 3.12] | 100 | 2.50 [2.49, 2.66] | 5.44 [5.09, 5.53] | 1,390 [1,371, 1,395] | 49.6 |

The embed phase is timed by polling every 100 ms. In the full index it includes loading the model.

## Reproduction

```sh
uv run --frozen python -m benchmarks.run_indexing medium --runs 3 --embed-runs 3
```

Raw observations and metrics are in [indexing-medium.json](indexing-medium.json).

### Inputs

- repository / repo: python-poetry/poetry
- repository / commit: 2950bd6e9a387cea84ecc808a598473443ad9b9c
- files / evals/retrieval/repos.lock.json: 68b408d36823f63e9f9815844412db211b80c017ec4ce0d036e1258d68a6b507
- edit counts: (1, 10, 100)
- rss sample interval ms: 50.0
- embedding model: jinaai/jina-embeddings-v2-base-code
- embedding model revision: 516f4baf13dec4ddddda8631e019b5737c8bc250

### Environment

- recorded at: 2026-12-16T12:53:17.850702+00:00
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
- load average at start: [5.27490234375, 7.54052734375, 7.55029296875]
- available ram bytes at start: 6192099328
- codeatlas version: codeatlas 0.1.0
- codeatlas commit: 08e13b51f02c2f4766bc19390830a5e0ca5c7f1b
- codeatlas uncommitted files: ['codeatlas/cli.py', 'codeatlas/search/service.py', 'codeatlas/store/app_store.py']
- codeatlas source sha256: f55e65db12aaec4ca5d8cc4319210c3889182cf6d7ba2b81e953733e4f2890e2

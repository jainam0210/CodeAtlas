# Indexing benchmark: large (django/django)

Each cell is the median, with [minimum, maximum] where runs differ. Job time is measured by the server, wall time by the runner including the request and polling. RSS is the sampled sum over the server and its parse workers, so shared pages count repeatedly. The repositories are snapshots without Git history.

## Structural index, embeddings off (N=3)

| Case | Job s | Wall s | Peak RSS MiB | DB MiB | WAL MiB | Files | Symbols | Edges | Chunks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| full | 30.58 [30.52, 30.97] | 30.60 [30.59, 30.99] | 558 [555, 560] | 300.2 | 0.0 | 5,413 | 53,162 | 238,698 | 53,139 |
| edit_1 | 4.26 [4.23, 4.29] | 4.35 [4.34, 4.36] | 363 [363, 364] | 301.2 | 0.0 | 5,413 | 53,162 | 238,698 | 53,140 |
| edit_10 | 4.56 [4.53, 4.59] | 4.61 [4.59, 4.64] | 362 [360, 363] | 301.5 | 0.0 | 5,413 | 53,162 | 238,698 | 53,148 |
| edit_100 | 12.86 [12.81, 13.11] | 12.94 [12.89, 13.16] | 585 [585, 586] | 304.0 | 0.0 | 5,413 | 53,162 | 238,698 | 53,225 |

## With local embeddings (N=1)

| Case | Embed phase s | Chunks embedded | Before embed s | Job s | Peak RSS MiB | DB MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| full | 10,206.25 | 53,119 | 30.47 | 10,236.62 | 1,426 | 537.9 |
| edit_1 | 2.80 | 1 | 7.24 | 9.99 | 1,404 | 538.8 |
| edit_10 | 2.81 | 10 | 6.32 | 9.07 | 1,425 | 539.2 |
| edit_100 | 5.82 | 101 | 15.25 | 21.02 | 1,633 | 541.6 |

The embed phase is timed by polling every 100 ms. In the full index it includes loading the model.

## Reproduction

```sh
uv run --frozen python -m benchmarks.run_indexing large --runs 3 --embed-runs 1
```

Raw observations and metrics are in [indexing-large.json](indexing-large.json).

### Inputs

- repository / repo: django/django
- repository / commit: 9e7cc2b628fe8fd3895986af9b7fc9525034c1b0
- files / evals/retrieval/repos.lock.json: 68b408d36823f63e9f9815844412db211b80c017ec4ce0d036e1258d68a6b507
- edit counts: (1, 10, 100)
- rss sample interval ms: 50.0
- embedding model: jinaai/jina-embeddings-v2-base-code
- embedding model revision: 516f4baf13dec4ddddda8631e019b5737c8bc250

### Environment

- recorded at: 2026-12-16T13:38:21.099095+00:00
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
- load average at start: [5.19091796875, 7.8642578125, 8.2431640625]
- available ram bytes at start: 6706876416
- codeatlas version: codeatlas 0.1.0
- codeatlas commit: 08e13b51f02c2f4766bc19390830a5e0ca5c7f1b
- codeatlas uncommitted files: ['codeatlas/cli.py', 'codeatlas/search/service.py', 'codeatlas/store/app_store.py']
- codeatlas source sha256: f55e65db12aaec4ca5d8cc4319210c3889182cf6d7ba2b81e953733e4f2890e2

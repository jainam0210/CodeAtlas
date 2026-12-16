# Indexing benchmark: small (encode/httpx)

Each cell is the median, with [minimum, maximum] where runs differ. Job time is measured by the server, wall time by the runner including the request and polling. RSS is the sampled sum over the server and its parse workers, so shared pages count repeatedly. The repositories are snapshots without Git history.

## Structural index, embeddings off (N=3)

| Case | Job s | Wall s | Peak RSS MiB | DB MiB | WAL MiB | Files | Symbols | Edges | Chunks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| full | 1.58 [1.43, 1.66] | 1.60 [1.52, 1.71] | 386 [385, 391] | 7.5 | 0.0 | 115 | 1,425 | 4,577 | 1,616 |
| edit_1 | 0.25 [0.16, 0.26] | 0.32 [0.21, 0.32] | 168 [166, 168] | 7.6 | 0.0 | 115 | 1,425 | 4,577 | 1,616 |
| edit_10 | 0.48 [0.45, 0.49] | 0.53 [0.53, 0.54] | 169 [168, 170] | 7.8 | 0.0 | 115 | 1,425 | 4,577 | 1,624 |
| edit_100 | 1.44 [1.16, 1.65] | 1.52 [1.17, 1.67] | 401 [401, 409] | 8.8 | 0.0 | 115 | 1,425 | 4,577 | 1,669 |

## With local embeddings (N=3)

| Case | Embed phase s | Chunks embedded | Before embed s | Job s | Peak RSS MiB | DB MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| full | 241.74 [234.53, 242.07] | 1,615 | 1.89 [1.78, 1.93] | 243.55 [236.21, 243.90] | 1,169 [1,169, 1,171] | 14.7 |
| edit_1 | 0.21 | 1 | 0.74 [0.63, 0.75] | 0.84 [0.82, 0.88] | 1,117 [1,117, 1,137] | 14.8 |
| edit_10 | 0.64 [0.63, 0.75] | 10 | 0.64 [0.64, 0.65] | 1.23 [1.20, 1.27] | 1,119 [1,119, 1,139] | 15.0 |
| edit_100 | 9.58 [9.37, 10.03] | 99 | 1.71 [1.50, 1.72] | 11.21 [10.75, 11.72] | 1,351 [1,342, 1,357] | 16.3 |

The embed phase is timed by polling every 100 ms. In the full index it includes loading the model.

## Reproduction

```sh
uv run --frozen python -m benchmarks.run_indexing small --runs 3 --embed-runs 3
```

Raw observations and metrics are in [indexing-small.json](indexing-small.json).

### Inputs

- repository / repo: encode/httpx
- repository / commit: 26d48e0634e6ee9cdc0533996db289ce4b430177
- files / evals/retrieval/repos.lock.json: 68b408d36823f63e9f9815844412db211b80c017ec4ce0d036e1258d68a6b507
- edit counts: (1, 10, 100)
- rss sample interval ms: 50.0
- embedding model: jinaai/jina-embeddings-v2-base-code
- embedding model revision: 516f4baf13dec4ddddda8631e019b5737c8bc250

### Environment

- recorded at: 2026-12-16T12:39:35.724459+00:00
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
- load average at start: [5.29638671875, 7.48974609375, 7.11865234375]
- available ram bytes at start: 5550555136
- codeatlas version: codeatlas 0.1.0
- codeatlas commit: 08e13b51f02c2f4766bc19390830a5e0ca5c7f1b
- codeatlas uncommitted files: ['codeatlas/cli.py', 'codeatlas/search/service.py', 'codeatlas/store/app_store.py']
- codeatlas source sha256: f55e65db12aaec4ca5d8cc4319210c3889182cf6d7ba2b81e953733e4f2890e2

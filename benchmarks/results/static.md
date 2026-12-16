# Static analysis evaluation

Qualified names compare equal whether `.` or `::` separates their components. File paths are exact. A declaration match requires its file, qualified name, kind and starting line to agree. Totals add up the counts of all languages.

## Original and current labels

13 call labels were changed after the first run. Both label sets are scored on the same exports. The tables after this one use the current labels. Languages without a changed label are left out here.

| Language | Label | Target F1, original | Target F1, current | Full F1, original | Full F1, current |
| --- | --- | ---: | ---: | ---: | ---: |
| **all** | imports | 0.966 | 0.966 | 0.966 | 0.966 |
| **all** | calls | 0.927 | 0.945 | 0.691 | 0.927 |
| **all** | inherits | 0.750 | 0.750 | 0.688 | 0.688 |
| **all** | all | 0.918 | 0.926 | 0.797 | 0.909 |
| c | calls | 1.000 | 1.000 | 0.333 | 1.000 |
| cpp | calls | 1.000 | 1.000 | 0.333 | 1.000 |
| java | calls | 0.667 | 0.889 | 0.000 | 0.889 |
| kotlin | calls | 0.727 | 0.727 | 0.000 | 0.545 |

## Declarations

| Language | Label | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| c | declarations | 10 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| cpp | declarations | 15 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| go | declarations | 14 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| java | declarations | 16 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| javascript | declarations | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| kotlin | declarations | 13 | 0 | 1 | 1.000 | 0.929 | 0.963 |
| python | declarations | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| rust | declarations | 12 | 0 | 1 | 1.000 | 0.923 | 0.960 |
| typescript | declarations | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| **all** | declarations | 116 | 0 | 2 | 1.000 | 0.983 | 0.991 |

## Edges: target match (source and destination, confidence ignored)

| Language | Label | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| c | imports | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| c | calls | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| cpp | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| cpp | calls | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| cpp | inherits | 1 | 1 | 1 | 0.500 | 0.500 | 0.500 |
| go | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| go | calls | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| go | inherits | 0 | 2 | 0 | 0.000 | — | 0.000 |
| java | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| java | calls | 4 | 0 | 1 | 1.000 | 0.800 | 0.889 |
| java | inherits | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| javascript | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| javascript | calls | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| javascript | inherits | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| kotlin | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| kotlin | calls | 4 | 1 | 2 | 0.800 | 0.667 | 0.727 |
| kotlin | inherits | 1 | 1 | 1 | 0.500 | 0.500 | 0.500 |
| python | imports | 4 | 1 | 0 | 0.800 | 1.000 | 0.889 |
| python | calls | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| python | inherits | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| rust | imports | 9 | 1 | 1 | 0.900 | 0.900 | 0.900 |
| rust | calls | 6 | 1 | 1 | 0.857 | 0.857 | 0.857 |
| rust | inherits | 1 | 1 | 1 | 0.500 | 0.500 | 0.500 |
| typescript | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| typescript | calls | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| typescript | inherits | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| **all** | imports | 43 | 2 | 1 | 0.956 | 0.977 | 0.966 |
| **all** | calls | 52 | 2 | 4 | 0.963 | 0.929 | 0.945 |
| **all** | inherits | 12 | 5 | 3 | 0.706 | 0.800 | 0.750 |
| **all** | all | 107 | 9 | 8 | 0.922 | 0.930 | 0.926 |

## Edges: full match (source, destination and confidence)

| Language | Label | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| c | imports | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| c | calls | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| cpp | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| cpp | calls | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| cpp | inherits | 0 | 2 | 2 | 0.000 | 0.000 | 0.000 |
| go | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| go | calls | 8 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| go | inherits | 0 | 2 | 0 | 0.000 | — | 0.000 |
| java | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| java | calls | 4 | 0 | 1 | 1.000 | 0.800 | 0.889 |
| java | inherits | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| javascript | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| javascript | calls | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| javascript | inherits | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| kotlin | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| kotlin | calls | 3 | 2 | 3 | 0.600 | 0.500 | 0.545 |
| kotlin | inherits | 1 | 1 | 1 | 0.500 | 0.500 | 0.500 |
| python | imports | 4 | 1 | 0 | 0.800 | 1.000 | 0.889 |
| python | calls | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| python | inherits | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| rust | imports | 9 | 1 | 1 | 0.900 | 0.900 | 0.900 |
| rust | calls | 6 | 1 | 1 | 0.857 | 0.857 | 0.857 |
| rust | inherits | 1 | 1 | 1 | 0.500 | 0.500 | 0.500 |
| typescript | imports | 4 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| typescript | calls | 7 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| typescript | inherits | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| **all** | imports | 43 | 2 | 1 | 0.956 | 0.977 | 0.966 |
| **all** | calls | 51 | 3 | 5 | 0.944 | 0.911 | 0.927 |
| **all** | inherits | 11 | 6 | 4 | 0.647 | 0.733 | 0.688 |
| **all** | all | 105 | 11 | 10 | 0.905 | 0.913 | 0.909 |

## Unresolved rate

Share of exported edges with confidence `unresolved`, beside the share in the labels.

| Language | Edge type | Exported | Unresolved | Rate | Labelled rate |
| --- | --- | ---: | ---: | ---: | ---: |
| c | imports | 6 | 0 | 0.000 | 0.000 |
| c | calls | 3 | 1 | 0.333 | 0.333 |
| cpp | imports | 4 | 0 | 0.000 | 0.000 |
| cpp | calls | 6 | 1 | 0.167 | 0.167 |
| cpp | inherits | 2 | 0 | 0.000 | 0.000 |
| go | imports | 4 | 0 | 0.000 | 0.000 |
| go | calls | 8 | 1 | 0.125 | 0.125 |
| go | inherits | 2 | 0 | 0.000 | — |
| java | imports | 4 | 0 | 0.000 | 0.000 |
| java | calls | 4 | 0 | 0.000 | 0.200 |
| java | inherits | 3 | 0 | 0.000 | 0.000 |
| javascript | imports | 4 | 0 | 0.000 | 0.000 |
| javascript | calls | 7 | 1 | 0.143 | 0.143 |
| javascript | inherits | 2 | 0 | 0.000 | 0.000 |
| kotlin | imports | 4 | 0 | 0.000 | 0.000 |
| kotlin | calls | 5 | 1 | 0.200 | 0.167 |
| kotlin | inherits | 2 | 0 | 0.000 | 0.000 |
| python | imports | 5 | 0 | 0.000 | 0.000 |
| python | calls | 7 | 1 | 0.143 | 0.143 |
| python | inherits | 2 | 0 | 0.000 | 0.000 |
| rust | imports | 10 | 0 | 0.000 | 0.000 |
| rust | calls | 7 | 2 | 0.286 | 0.143 |
| rust | inherits | 2 | 1 | 0.500 | 0.000 |
| typescript | imports | 4 | 0 | 0.000 | 0.000 |
| typescript | calls | 7 | 1 | 0.143 | 0.143 |
| typescript | inherits | 2 | 0 | 0.000 | 0.000 |

## Every disagreement

- cpp, inherits, extra target: `src/leaf.cpp::Leaf` → `api`
- cpp, inherits, missing target: `src/leaf.cpp::Leaf` → `include/middle.hpp::middle.Middle`
- cpp, inherits, confidence: `include/middle.hpp::middle.Middle` → `include/base.hpp::base.Base` is inferred, labelled confirmed
- go, inherits, extra target: `eval.example/fixture/leaf.Leaf` → `eval.example/fixture/api.Public`
- go, inherits, extra target: `eval.example/fixture/middle.Middle` → `eval.example/fixture/base.Base`
- java, calls, missing target: `fixture.leaf.Leaf.dynamic` → `callbacks[index].getAsInt`
- kotlin, declarations, missing: `src/leaf/Leaf.kt fixture.leaf.dynamic function 19`
- kotlin, calls, extra target: `fixture.leaf.Leaf.run` → `shared`
- kotlin, calls, missing target: `fixture.leaf.Leaf.run` → `fixture.leaf.Leaf.run.shared`
- kotlin, calls, missing target: `fixture.leaf.dynamic` → `callbacks[index]`
- kotlin, calls, confidence: `fixture.leaf.Leaf.run` → `fixture.rival.shared` is confirmed, labelled inferred
- kotlin, inherits, extra target: `fixture.leaf.Leaf` → `fixture.api.Public`
- kotlin, inherits, missing target: `fixture.leaf.Leaf` → `fixture.middle.Middle`
- python, imports, extra target: `pkg/use.py` → `pkg/__init__.py`
- rust, declarations, missing: `src/malformed.rs fixture_rust.malformed.intact function 1`
- rust, imports, extra target: `src/leaf.rs` → `src/lib.rs`
- rust, imports, missing target: `src/leaf.rs` → `src/rival.rs`
- rust, calls, extra target: `fixture_rust.leaf.Leaf.run` → `shared`
- rust, calls, missing target: `fixture_rust.leaf.Leaf.run` → `fixture_rust.leaf.Leaf.run.shared`
- rust, inherits, extra target: `fixture_rust.leaf.Leaf` → `Parent`
- rust, inherits, missing target: `fixture_rust.leaf.Leaf` → `fixture_rust.middle.Middle`

## Reproduction

```sh
uv run --frozen python -m evals.run_static
```

Raw observations and metrics are in [static.json](static.json).

### Inputs

- labels / evals/fixtures/c/expected.json: 806e5cb4a75fae795fdb82ff0af59052d151a43b1e81c40c59e668a53804c610
- labels / evals/fixtures/cpp/expected.json: 255304cbe92e50398d3d678a13f152332b14e9276052fb5f361fbb7938fb13d5
- labels / evals/fixtures/go/expected.json: 18535e1493213523ca86065037fa352cc8213519da59c6179e9dffea19dcc8a4
- labels / evals/fixtures/java/expected.json: 4d69e45f95095177ce6dfcdbf2724be58b8cd35e4fe34a137a24296606fb6e99
- labels / evals/fixtures/javascript/expected.json: f7170c0ccc0e2618a30990f012dd81876702e888a48f2b3638b0c601129713a3
- labels / evals/fixtures/kotlin/expected.json: 075baa2fa2acc3d629e2b0f4bda5bdfdb6fc1620460291b74edadbc542e71c75
- labels / evals/fixtures/python/expected.json: 0ceb686f12a8b3792db03aaf62619db5a462109219d70d7c9a96300494df49be
- labels / evals/fixtures/rust/expected.json: d9f810ff2ed2153edd6fe9791d38f7dd6ab1863735a76bcae30fe9ddeb50c4ba
- labels / evals/fixtures/typescript/expected.json: ae524ca1c0800dfa57ab2f88f3d61d3c432334d359aa737d1ff3aad430006b44
- labels / evals/fixtures/label changes.json: d3d77e9308c9edfa434ae9ca624e7451322f7d4e91513c2d3c50b70534e25c6a

### Environment

- recorded at: 2026-12-16T17:08:03.868025+00:00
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
- load average at start: [0.88720703125, 1.25830078125, 3.25341796875]
- available ram bytes at start: 9274830848
- codeatlas version: codeatlas 0.1.0
- codeatlas commit: 08e13b51f02c2f4766bc19390830a5e0ca5c7f1b
- codeatlas uncommitted files: ['codeatlas/cli.py', 'codeatlas/search/service.py', 'codeatlas/store/app_store.py']
- codeatlas source sha256: f55e65db12aaec4ca5d8cc4319210c3889182cf6d7ba2b81e953733e4f2890e2

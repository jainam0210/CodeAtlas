# Impact evaluation

Reverse impact at depth 5, with the default edge types and minimum inferred confidence. Five labelled targets per language. Totals add up the counts of all languages.

| Language | Dependants | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| c | direct | 6 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| c | transitive | 2 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| cpp | direct | 6 | 2 | 0 | 0.750 | 1.000 | 0.857 |
| cpp | transitive | 4 | 0 | 1 | 1.000 | 0.800 | 0.889 |
| go | direct | 6 | 3 | 0 | 0.667 | 1.000 | 0.800 |
| go | transitive | 6 | 2 | 0 | 0.750 | 1.000 | 0.857 |
| java | direct | 6 | 3 | 0 | 0.667 | 1.000 | 0.800 |
| java | transitive | 6 | 2 | 0 | 0.750 | 1.000 | 0.857 |
| javascript | direct | 6 | 4 | 0 | 0.600 | 1.000 | 0.750 |
| javascript | transitive | 5 | 1 | 0 | 0.833 | 1.000 | 0.909 |
| kotlin | direct | 6 | 2 | 0 | 0.750 | 1.000 | 0.857 |
| kotlin | transitive | 4 | 0 | 1 | 1.000 | 0.800 | 0.889 |
| python | direct | 6 | 4 | 0 | 0.600 | 1.000 | 0.750 |
| python | transitive | 5 | 3 | 0 | 0.625 | 1.000 | 0.769 |
| rust | direct | 10 | 2 | 1 | 0.833 | 0.909 | 0.870 |
| rust | transitive | 4 | 1 | 1 | 0.800 | 0.800 | 0.800 |
| typescript | direct | 6 | 4 | 0 | 0.600 | 1.000 | 0.750 |
| typescript | transitive | 5 | 1 | 0 | 0.833 | 1.000 | 0.909 |
| **all** | direct | 58 | 24 | 1 | 0.707 | 0.983 | 0.823 |
| **all** | transitive | 41 | 10 | 3 | 0.804 | 0.932 | 0.863 |

The cycle warning agrees with the label for 44 of 45 targets.

## Every discrepancy and its cause

- cpp, target `file:include/base.hpp`: direct FP symbol:include/middle.hpp::middle.Middle. inherits from include/base.hpp::base::Base (include/base.hpp::base::Base is a member of the target; the labels count only dependants of the target itself)
- cpp, target `file:include/rival.hpp`: direct FP symbol:src/leaf.cpp::Leaf.run. calls include/rival.hpp::rival::shared (include/rival.hpp::rival::shared is a member of the target; the labels count only dependants of the target itself)
- cpp, target `symbol:include/base.hpp::base.Base`: transitive FN symbol:src/leaf.cpp::Leaf. Normalized export lacks a qualifying edge on the labelled path: inherits src/leaf.cpp::Leaf → include/middle.hpp::middle.Middle
- go, target `file:base/base.go`: direct FP symbol:eval.example/fixture/middle.Middle. inherits from eval.example/fixture/base.Base (eval.example/fixture/base.Base is a member of the target; the labels count only dependants of the target itself)
- go, target `file:base/base.go`: direct FP symbol:eval.example/fixture/middle.Value. calls eval.example/fixture/base.Shared (eval.example/fixture/base.Shared is a member of the target; the labels count only dependants of the target itself)
- go, target `file:base/base.go`: transitive FP symbol:eval.example/fixture/api.Value. calls eval.example/fixture/middle.Value which calls eval.example/fixture/base.Shared (eval.example/fixture/base.Shared is a member of the target; the labels count only dependants of the target itself)
- go, target `file:base/base.go`: transitive FP symbol:eval.example/fixture/leaf.Leaf.Run. calls eval.example/fixture/api.Value which calls eval.example/fixture/middle.Value which calls eval.example/fixture/base.Shared (eval.example/fixture/base.Shared is a member of the target; the labels count only dependants of the target itself)
- go, target `file:rival/rival.go`: direct FP symbol:eval.example/fixture/leaf.Leaf.Run. calls eval.example/fixture/rival.Shared (eval.example/fixture/rival.Shared is a member of the target; the labels count only dependants of the target itself)
- java, target `file:fixture/base/Base.java`: direct FP symbol:fixture.leaf.Leaf.run. calls fixture.base.Base.shared (fixture.base.Base.shared is a member of the target; the labels count only dependants of the target itself)
- java, target `file:fixture/base/Base.java`: direct FP symbol:fixture.middle.Middle. inherits from fixture.base.Base (fixture.base.Base is a member of the target; the labels count only dependants of the target itself)
- java, target `file:fixture/base/Base.java`: transitive FP symbol:fixture.api.Public. inherits from fixture.middle.Middle which inherits from fixture.base.Base (fixture.base.Base is a member of the target; the labels count only dependants of the target itself)
- java, target `file:fixture/base/Base.java`: transitive FP symbol:fixture.leaf.Leaf. inherits from fixture.api.Public which inherits from fixture.middle.Middle which inherits from fixture.base.Base (fixture.base.Base is a member of the target; the labels count only dependants of the target itself)
- java, target `symbol:fixture.base.Base`: direct FP symbol:fixture.leaf.Leaf.run. calls fixture.base.Base.shared (fixture.base.Base.shared is a member of the target; the labels count only dependants of the target itself)
- javascript, target `file:lib/base.js`: direct FP symbol:lib/middle.Middle. inherits from lib/base.Base (lib/base.Base is a member of the target; the labels count only dependants of the target itself)
- javascript, target `file:lib/base.js`: direct FP symbol:lib/use.Leaf.run. calls lib/base.Base.work (lib/base.Base.work is a member of the target; the labels count only dependants of the target itself)
- javascript, target `file:lib/base.js`: transitive FP symbol:lib/use.Leaf. inherits from lib/middle.Middle which inherits from lib/base.Base (lib/base.Base is a member of the target; the labels count only dependants of the target itself)
- javascript, target `file:lib/rival.js`: direct FP symbol:lib/use.Leaf.run. calls lib/rival.shared (lib/rival.shared is a member of the target; the labels count only dependants of the target itself)
- javascript, target `symbol:lib/base.Base`: direct FP symbol:lib/use.Leaf.run. calls lib/base.Base.work (lib/base.Base.work is a member of the target; the labels count only dependants of the target itself)
- kotlin, target `file:src/base/Base.kt`: direct FP symbol:fixture.middle.Middle. inherits from fixture.base.Base (fixture.base.Base is a member of the target; the labels count only dependants of the target itself)
- kotlin, target `file:src/rival/Rival.kt`: direct FP symbol:fixture.leaf.Leaf.run. calls fixture.rival.shared (fixture.rival.shared is a member of the target; the labels count only dependants of the target itself)
- kotlin, target `symbol:fixture.base.Base`: transitive FN symbol:fixture.leaf.Leaf. Normalized export lacks a qualifying edge on the labelled path: inherits fixture.leaf.Leaf → fixture.middle.Middle
- python, target `file:pkg/base.py`: direct FP symbol:pkg.middle.Middle. inherits from pkg.base.Base (pkg.base.Base is a member of the target; the labels count only dependants of the target itself)
- python, target `file:pkg/base.py`: direct FP symbol:pkg.use.Leaf.run.shared. calls pkg.base.Base.work (pkg.base.Base.work is a member of the target; the labels count only dependants of the target itself)
- python, target `file:pkg/base.py`: transitive FP symbol:pkg.use.Leaf. inherits from pkg.middle.Middle which inherits from pkg.base.Base (pkg.base.Base is a member of the target; the labels count only dependants of the target itself)
- python, target `file:pkg/base.py`: transitive FP symbol:pkg.use.Leaf.run. calls pkg.use.Leaf.run.shared which calls pkg.base.Base.work (pkg.base.Base.work is a member of the target; the labels count only dependants of the target itself)
- python, target `file:pkg/rival.py`: direct FP symbol:pkg.use.Leaf.run. calls pkg.rival.shared (pkg.rival.shared is a member of the target; the labels count only dependants of the target itself)
- python, target `symbol:pkg.base.Base`: direct FP symbol:pkg.use.Leaf.run.shared. calls pkg.base.Base.work (pkg.base.Base.work is a member of the target; the labels count only dependants of the target itself)
- python, target `symbol:pkg.base.Base`: transitive FP symbol:pkg.use.Leaf.run. calls pkg.use.Leaf.run.shared which calls pkg.base.Base.work (pkg.base.Base.work is a member of the target; the labels count only dependants of the target itself)
- rust, target `file:src/base.rs`: direct FP symbol:fixture_rust.middle.Middle. inherits from fixture_rust::base::Base (fixture_rust::base::Base is a member of the target; the labels count only dependants of the target itself)
- rust, target `file:src/rival.rs`: direct FP symbol:fixture_rust.leaf.Leaf.run. calls fixture_rust::rival::shared (fixture_rust::rival::shared is a member of the target; the labels count only dependants of the target itself)
- rust, target `file:src/rival.rs`: direct FN file:src/leaf.rs. The node appeared in the other depth category.
- rust, target `file:src/rival.rs`: transitive FP file:src/leaf.rs. imports src/lib.rs which imports src/rival.rs
- rust, target `symbol:fixture_rust.base.Base`: transitive FN symbol:fixture_rust.leaf.Leaf. Normalized export lacks a qualifying edge on the labelled path: inherits fixture_rust.leaf.Leaf → fixture_rust.middle.Middle
- typescript, target `file:lib/base.ts`: direct FP symbol:lib/middle.Middle. inherits from lib/base.Base (lib/base.Base is a member of the target; the labels count only dependants of the target itself)
- typescript, target `file:lib/base.ts`: direct FP symbol:lib/use.Leaf.run. calls lib/base.Base.work (lib/base.Base.work is a member of the target; the labels count only dependants of the target itself)
- typescript, target `file:lib/base.ts`: transitive FP symbol:lib/use.Leaf. inherits from lib/middle.Middle which inherits from lib/base.Base (lib/base.Base is a member of the target; the labels count only dependants of the target itself)
- typescript, target `file:lib/rival.ts`: direct FP symbol:lib/use.Leaf.run. calls lib/rival.shared (lib/rival.shared is a member of the target; the labels count only dependants of the target itself)
- typescript, target `symbol:lib/base.Base`: direct FP symbol:lib/use.Leaf.run. calls lib/base.Base.work (lib/base.Base.work is a member of the target; the labels count only dependants of the target itself)
- rust, target `symbol:fixture_rust.leaf.Leaf.local`: cycle warning is True, labelled False.

## Reproduction

```sh
uv run --frozen python -m evals.run_impact
```

Raw observations and metrics are in [impact.json](impact.json).

### Inputs

- parameters / depth: 5
- parameters / min confidence: inferred
- parameters / max nodes: 2000
- labels / evals/fixtures/c/expected.json: 806e5cb4a75fae795fdb82ff0af59052d151a43b1e81c40c59e668a53804c610
- labels / evals/fixtures/cpp/expected.json: 8d40f2deced546aa19175af4a2e642eac4b9812f9a2bc33b5ed35c2b4cac1e7c
- labels / evals/fixtures/go/expected.json: 18535e1493213523ca86065037fa352cc8213519da59c6179e9dffea19dcc8a4
- labels / evals/fixtures/java/expected.json: 4d69e45f95095177ce6dfcdbf2724be58b8cd35e4fe34a137a24296606fb6e99
- labels / evals/fixtures/javascript/expected.json: f7170c0ccc0e2618a30990f012dd81876702e888a48f2b3638b0c601129713a3
- labels / evals/fixtures/kotlin/expected.json: 075baa2fa2acc3d629e2b0f4bda5bdfdb6fc1620460291b74edadbc542e71c75
- labels / evals/fixtures/python/expected.json: 0ceb686f12a8b3792db03aaf62619db5a462109219d70d7c9a96300494df49be
- labels / evals/fixtures/rust/expected.json: d9f810ff2ed2153edd6fe9791d38f7dd6ab1863735a76bcae30fe9ddeb50c4ba
- labels / evals/fixtures/typescript/expected.json: ae524ca1c0800dfa57ab2f88f3d61d3c432334d359aa737d1ff3aad430006b44

### Environment

- recorded at: 2026-12-16T12:03:03.492527+00:00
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
- load average at start: [3.79296875, 3.44580078125, 2.58154296875]
- available ram bytes at start: 6199226368
- codeatlas version: codeatlas 0.1.0
- codeatlas commit: 08e13b51f02c2f4766bc19390830a5e0ca5c7f1b
- codeatlas uncommitted files: ['codeatlas/cli.py']
- codeatlas source sha256: def3413b494828af8237363822af75f2373cbd07b3531e11b00804c2c26ee1f5

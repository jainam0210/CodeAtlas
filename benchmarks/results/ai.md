# AI answer evaluation

Provider gemini, model gemini-3.5-flash-lite, retrieval mode as shipped (hybrid_graph), no cache. A valid citation points to an excerpt the model was given. It does not prove the claim.

| Metric | Value |
| --- | --- |
| Questions sent / failed | 25 / 8 |
| Citation validity rate | 1.000 (27 valid, 0 removed) |
| Answers with a removed citation | 0 |
| Repository claims | 23 |
| Unsupported-claim rate | 0.000 (0) |
| Unverified-claim rate (no citation) | 0.087 (2) |
| Weakly supported claims (a named identifier is not in the cited lines) | 0.043 (1) |
| Labelled evidence among the excerpts sent | 4 of 13 |
| Labelled evidence cited | 4 of 13 |
| Unanswerable questions declared insufficient | 4 of 4 |
| Answerable questions declared insufficient | 3 of 13 |
| Time to the final answer, median | 6.7 s [3.1, 37.7] |
| Time to the first text, median | 6.5 s [2.4, 36.9] |
| Input tokens, median | 10,161 [5,604, 11,478] |
| Output tokens, median | 213 [85, 359] |
| Tokens in total, input / output | 168,993 / 3,559 |

## Correctness (LLM-judged)

**LLM-judged** by openai/gpt-oss-120b (groq) against reference answers that were drafted by a coding agent from the source. No person has checked the verdicts or the references yet.

| Verdict (LLM-judged) | Answers |
| --- | ---: |
| correct | 6 |
| partially correct | 3 |
| incorrect | 4 |
| judge failed | 0 |

## By question

| Question | Result | Claims | Evidence sent | Evidence cited | LLM-judged |
| --- | --- | ---: | --- | --- | --- |
| flask-01 | answered | 2 | yes | yes | correct |
| flask-03 | insufficient evidence | 2 | no | no | partially correct |
| flask-05 | failed | — | yes | — | — |
| flask-07 | answered | 3 | yes | yes | correct |
| flask-09 | failed | — | no | — | — |
| none-01 | failed | — | — | — | — |
| httpx-01 | answered | 2 | yes | yes | correct |
| httpx-03 | failed | — | yes | — | — |
| httpx-05 | failed | — | no | — | — |
| httpx-07 | failed | — | yes | — | — |
| httpx-09 | failed | — | yes | — | — |
| none-02 | insufficient evidence | 0 | — | — | — |
| none-03 | insufficient evidence | 0 | — | — | — |
| zod-01 | failed | — | yes | — | — |
| zod-03 | answered | 1 | no | no | correct |
| zod-05 | answered | 2 | no | no | incorrect |
| zod-07 | answered | 2 | yes | yes | correct |
| zod-09 | answered | 2 | no | no | incorrect |
| none-04 | insufficient evidence | 0 | — | — | — |
| cobra-01 | insufficient evidence | 0 | no | no | incorrect |
| cobra-03 | insufficient evidence | 0 | no | no | incorrect |
| cobra-05 | answered | 3 | no | no | partially correct |
| cobra-07 | answered | 1 | no | no | correct |
| cobra-09 | answered | 2 | no | no | partially correct |
| none-05 | insufficient evidence | 1 | — | — | — |

## Failures

- flask-05: Gemini is temporarily unavailable (503). Try again in a moment. Gemini said: "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later."
- flask-09: Gemini did not answer in time.
- none-01: Gemini is temporarily unavailable (503). Try again in a moment. Gemini said: "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later."
- httpx-03: Gemini is temporarily unavailable (503). Try again in a moment. Gemini said: "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later."
- httpx-05: Gemini is temporarily unavailable (503). Try again in a moment. Gemini said: "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later."
- httpx-07: Gemini is temporarily unavailable (503). Try again in a moment. Gemini said: "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later."
- httpx-09: Gemini is temporarily unavailable (503). Try again in a moment. Gemini said: "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later."
- zod-01: Gemini is temporarily unavailable (503). Try again in a moment. Gemini said: "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later."

## Reproduction

```sh
uv run --frozen python -m evals.run_ai --provider gemini --judge groq
```

Raw observations and metrics are in [ai.json](ai.json).

### Inputs

- provider: gemini
- model: gemini-3.5-flash-lite
- judge model: openai/gpt-oss-120b
- repositories / flask / repo: pallets/flask
- repositories / flask / commit: 2c1b30d0503cfb064f1cb252e6614a06915a362a
- repositories / httpx / repo: encode/httpx
- repositories / httpx / commit: 26d48e0634e6ee9cdc0533996db289ce4b430177
- repositories / zod / repo: colinhacks/zod
- repositories / zod / commit: e30870369d5b8f31ff4d0130d4439fd997deb523
- repositories / cobra / repo: spf13/cobra
- repositories / cobra / commit: 40b5bc1437a564fc795d388b23835e84f54cd1d1
- files / evals/ai/questions.json: f97101358ce2a827ef7dedfdb327fe31b1cc2b43d70fc0dd6458ebbc55b05b76
- files / evals/retrieval/dev.json: 503635332a065a7062ab10bc2f3732c4d396a6c437202dc7e554fd16e1cc518d
- files / evals/retrieval/repos.lock.json: 68b408d36823f63e9f9815844412db211b80c017ec4ce0d036e1258d68a6b507
- embedding model: jinaai/jina-embeddings-v2-base-code
- embedding model revision: 516f4baf13dec4ddddda8631e019b5737c8bc250

### Environment

- recorded at: 2026-12-16T16:33:52.768951+00:00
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
- load average at start: [2.27490234375, 6.26513671875, 7.59521484375]
- available ram bytes at start: 11721621504
- codeatlas version: codeatlas 0.1.0
- codeatlas commit: 08e13b51f02c2f4766bc19390830a5e0ca5c7f1b
- codeatlas uncommitted files: ['codeatlas/cli.py', 'codeatlas/search/service.py', 'codeatlas/store/app_store.py']
- codeatlas source sha256: f55e65db12aaec4ca5d8cc4319210c3889182cf6d7ba2b81e953733e4f2890e2

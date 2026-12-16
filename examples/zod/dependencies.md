# Dependency data: zod

- Commit: `e30870369d5b8f31ff4d0130d4439fd997deb523`
- Generated: 2026-12-16T17:56:52.481163Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## File dependency graph (top 30 files by PageRank)

Solid arrows are confirmed imports, dotted arrows inferred ones.

```mermaid
graph LR
  n0["src/index.ts"]
  n1["deno/lib/index.ts"]
  n2["src/external.ts"]
  n3["deno/lib/external.ts"]
  n4["src/helpers/util.ts"]
  n5["deno/lib/helpers/util.ts"]
  n6["src/ZodError.ts"]
  n7["deno/lib/ZodError.ts"]
  n8["src/helpers/typeAliases.ts"]
  n9["deno/lib/helpers/typeAliases.ts"]
  n10["src/errors.ts"]
  n11["deno/lib/errors.ts"]
  n12["src/helpers/parseUtil.ts"]
  n13["deno/lib/helpers/parseUtil.ts"]
  n14["src/types.ts"]
  n15["src/locales/en.ts"]
  n16["deno/lib/types.ts"]
  n17["deno/lib/locales/en.ts"]
  n18["deno/lib/__tests__/Mocker.ts"]
  n19["src/__tests__/Mocker.ts"]
  n20["deno/lib/__tests__/crazySchema.ts"]
  n21["src/__tests__/crazySchema.ts"]
  n22["src/helpers/enumUtil.ts"]
  n23["src/helpers/errorUtil.ts"]
  n24["src/helpers/partialUtil.ts"]
  n25["src/standard-schema.ts"]
  n26["deno/lib/helpers/enumUtil.ts"]
  n27["deno/lib/helpers/errorUtil.ts"]
  n28["deno/lib/helpers/partialUtil.ts"]
  n29["deno/lib/standard-schema.ts"]
  n11 --> n17
  n11 --> n7
  n3 --> n11
  n3 --> n13
  n3 --> n9
  n3 --> n5
  n3 --> n16
  n3 --> n7
  n13 --> n11
  n13 --> n5
  n13 --> n17
  n13 --> n7
  n28 --> n1
  n1 --> n3
  n17 --> n5
  n17 --> n7
  n16 --> n11
  n16 --> n26
  n16 --> n27
  n16 --> n13
  n16 --> n28
  n16 --> n9
  n16 --> n5
  n16 --> n29
  n16 --> n7
  n6 --> n8
  n6 --> n4
  n6 --> n0
  n21 --> n0
  n10 --> n6
  n10 --> n15
  n2 --> n6
  n2 --> n10
  n2 --> n12
  n2 --> n8
  n2 --> n4
  n2 --> n14
  n12 --> n6
  n12 --> n10
  n12 --> n4
  n12 --> n15
  n24 --> n0
  n0 --> n2
  n15 --> n6
  n15 --> n4
  n14 --> n6
  n14 --> n10
  n14 --> n22
  n14 --> n23
  n14 --> n12
  n14 --> n24
  n14 --> n8
  n14 --> n4
  n14 --> n25
  n7 --> n9
  n7 --> n5
  n7 --> n1
  n20 --> n1
```

## All files

| File | Imports | Imported by | PageRank |
|---|---|---|---|
| `.dependency-cruiser.js` | 0 | 0 | 0.0017 |
| `.devcontainer/devcontainer.json` | 0 | 0 | 0.0017 |
| `.editorconfig` | 0 | 0 | 0.0017 |
| `.eslintignore` | 0 | 0 | 0.0017 |
| `.eslintrc.js` | 0 | 0 | 0.0017 |
| `.github/workflows/release-canary.yml` | 0 | 0 | 0.0017 |
| `.github/workflows/release.yml` | 0 | 0 | 0.0017 |
| `.github/workflows/test.yml` | 0 | 0 | 0.0017 |
| `.gitignore` | 0 | 0 | 0.0017 |
| `.husky/.gitignore` | 0 | 0 | 0.0017 |
| `.husky/pre-commit` | 0 | 0 | 0.0017 |
| `.husky/pre-push` | 0 | 0 | 0.0017 |
| `.nojekyll` | 0 | 0 | 0.0017 |
| `.prettierrc.yaml` | 0 | 0 | 0.0017 |
| `.vscode/launch.json` | 0 | 0 | 0.0017 |
| `.vscode/settings.json` | 0 | 0 | 0.0017 |
| `CHANGELOG.md` | 0 | 0 | 0.0017 |
| `CODE_OF_CONDUCT.md` | 0 | 0 | 0.0017 |
| `CONTRIBUTING.md` | 0 | 0 | 0.0017 |
| `ERROR_HANDLING.md` | 0 | 0 | 0.0017 |
| `FUNDING.json` | 0 | 0 | 0.0017 |
| `FUNDING.yml` | 0 | 0 | 0.0017 |
| `LICENSE` | 0 | 0 | 0.0017 |
| `MIGRATION.md` | 0 | 0 | 0.0017 |
| `README.md` | 0 | 0 | 0.0017 |
| `README_KO.md` | 0 | 0 | 0.0017 |
| `README_ZH.md` | 0 | 0 | 0.0017 |
| `_redirects` | 0 | 0 | 0.0017 |
| `blog/clerk-fellowship.md` | 0 | 0 | 0.0017 |
| `blog/index.html` | 0 | 0 | 0.0017 |
| `configs/babel-jest.config.json` | 0 | 0 | 0.0017 |
| `configs/babel.config.js` | 0 | 0 | 0.0017 |
| `configs/jest.config.json` | 0 | 0 | 0.0017 |
| `configs/rollup.config.js` | 1 | 0 | 0.0017 |
| `configs/swc-jest.config.json` | 0 | 0 | 0.0017 |
| `configs/ts-jest.config.json` | 0 | 0 | 0.0017 |
| `configs/tsconfig.base.json` | 0 | 0 | 0.0017 |
| `configs/tsconfig.cjs.json` | 0 | 0 | 0.0017 |
| `configs/tsconfig.esm.json` | 0 | 0 | 0.0017 |
| `configs/tsconfig.test.json` | 0 | 0 | 0.0017 |
| `configs/tsconfig.types.json` | 0 | 0 | 0.0017 |
| `configs/vitest.config.ts` | 1 | 0 | 0.0017 |
| `deno-build.mjs` | 2 | 0 | 0.0017 |
| `deno/lib/README.md` | 0 | 0 | 0.0017 |
| `deno/lib/ZodError.ts` | 3 | 8 | 0.0286 |
| `deno/lib/__tests__/Mocker.ts` | 0 | 3 | 0.0044 |
| `deno/lib/__tests__/all-errors.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/anyunknown.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/array.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/async-parsing.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/async-refinements.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/base.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/bigint.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/branded.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/catch.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/coerce.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/complex.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/crazySchema.ts` | 1 | 1 | 0.0031 |
| `deno/lib/__tests__/custom.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/date.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/deepmasking.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/default.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/description.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/discriminated-unions.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/enum.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/error.test.ts` | 4 | 0 | 0.0017 |
| `deno/lib/__tests__/firstparty.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/firstpartyschematypes.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/function.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/generics.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/instanceof.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/intersection.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/literal.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/map.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/masking.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/mocker.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/nan.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/nativeEnum.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/nullable.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/number.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/object-augmentation.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/object.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/optional.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/parseUtil.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/parser.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/partials.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/pickomit.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/pipeline.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/preprocess.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/primitive.test.ts` | 4 | 0 | 0.0017 |
| `deno/lib/__tests__/promise.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/readonly.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/record.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/recursive.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/refine.test.ts` | 4 | 0 | 0.0017 |
| `deno/lib/__tests__/safeparse.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/set.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/standard-schema.test.ts` | 4 | 0 | 0.0017 |
| `deno/lib/__tests__/string.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/transformer.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/__tests__/tuple.test.ts` | 4 | 0 | 0.0017 |
| `deno/lib/__tests__/unions.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/validations.test.ts` | 2 | 0 | 0.0017 |
| `deno/lib/__tests__/void.test.ts` | 3 | 0 | 0.0017 |
| `deno/lib/benchmarks/datetime.ts` | 1 | 1 | 0.0019 |
| `deno/lib/benchmarks/discriminatedUnion.ts` | 2 | 1 | 0.0019 |
| `deno/lib/benchmarks/index.ts` | 9 | 0 | 0.0017 |
| `deno/lib/benchmarks/ipv4.ts` | 1 | 1 | 0.0019 |
| `deno/lib/benchmarks/object.ts` | 2 | 1 | 0.0019 |
| `deno/lib/benchmarks/primitives.ts` | 3 | 1 | 0.0019 |
| `deno/lib/benchmarks/realworld.ts` | 2 | 1 | 0.0019 |
| `deno/lib/benchmarks/string.ts` | 2 | 1 | 0.0019 |
| `deno/lib/benchmarks/union.ts` | 2 | 1 | 0.0019 |
| `deno/lib/errors.ts` | 2 | 3 | 0.0157 |
| `deno/lib/external.ts` | 6 | 1 | 0.0697 |
| `deno/lib/helpers/enumUtil.ts` | 0 | 1 | 0.0028 |
| `deno/lib/helpers/errorUtil.ts` | 0 | 1 | 0.0028 |
| `deno/lib/helpers/parseUtil.ts` | 4 | 3 | 0.0141 |
| `deno/lib/helpers/partialUtil.ts` | 1 | 1 | 0.0028 |
| `deno/lib/helpers/typeAliases.ts` | 0 | 3 | 0.0208 |
| `deno/lib/helpers/util.ts` | 0 | 35 | 0.0492 |
| `deno/lib/index.ts` | 1 | 64 | 0.0800 |
| `deno/lib/locales/en.ts` | 2 | 2 | 0.0113 |
| `deno/lib/mod.ts` | 1 | 0 | 0.0017 |
| `deno/lib/standard-schema.ts` | 0 | 1 | 0.0028 |
| `deno/lib/types.ts` | 9 | 1 | 0.0116 |
| `index.d.ts` | 0 | 0 | 0.0017 |
| `index.html` | 0 | 0 | 0.0017 |
| `jest.config.json` | 0 | 0 | 0.0017 |
| `logo.svg` | 0 | 0 | 0.0017 |
| `package.json` | 0 | 0 | 0.0017 |
| `playground.ts` | 1 | 0 | 0.0017 |
| `robots.txt` | 0 | 0 | 0.0017 |
| `src/ZodError.ts` | 3 | 8 | 0.0294 |
| `src/__tests__/Mocker.ts` | 0 | 3 | 0.0044 |
| `src/__tests__/all-errors.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/anyunknown.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/array.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/async-parsing.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/async-refinements.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/base.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/bigint.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/branded.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/catch.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/coerce.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/complex.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/crazySchema.ts` | 1 | 1 | 0.0031 |
| `src/__tests__/custom.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/date.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/deepmasking.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/default.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/description.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/discriminated-unions.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/enum.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/error.test.ts` | 4 | 0 | 0.0017 |
| `src/__tests__/firstparty.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/firstpartyschematypes.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/function.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/generics.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/instanceof.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/intersection.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/language-server.source.ts` | 1 | 0 | 0.0017 |
| `src/__tests__/language-server.test.ts` | 1 | 0 | 0.0017 |
| `src/__tests__/literal.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/map.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/masking.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/mocker.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/nan.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/nativeEnum.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/nullable.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/number.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/object-augmentation.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/object-in-es5-env.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/object.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/optional.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/parseUtil.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/parser.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/partials.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/pickomit.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/pipeline.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/preprocess.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/primitive.test.ts` | 4 | 0 | 0.0017 |
| `src/__tests__/promise.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/readonly.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/record.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/recursive.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/refine.test.ts` | 4 | 0 | 0.0017 |
| `src/__tests__/safeparse.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/set.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/standard-schema.test.ts` | 4 | 0 | 0.0017 |
| `src/__tests__/string.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/transformer.test.ts` | 3 | 0 | 0.0017 |
| `src/__tests__/tuple.test.ts` | 4 | 0 | 0.0017 |
| `src/__tests__/unions.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/validations.test.ts` | 2 | 0 | 0.0017 |
| `src/__tests__/void.test.ts` | 3 | 0 | 0.0017 |
| `src/benchmarks/datetime.ts` | 1 | 1 | 0.0019 |
| `src/benchmarks/discriminatedUnion.ts` | 2 | 1 | 0.0019 |
| `src/benchmarks/index.ts` | 9 | 0 | 0.0017 |
| `src/benchmarks/ipv4.ts` | 1 | 1 | 0.0019 |
| `src/benchmarks/object.ts` | 2 | 1 | 0.0019 |
| `src/benchmarks/primitives.ts` | 3 | 1 | 0.0019 |
| `src/benchmarks/realworld.ts` | 2 | 1 | 0.0019 |
| `src/benchmarks/string.ts` | 2 | 1 | 0.0019 |
| `src/benchmarks/union.ts` | 2 | 1 | 0.0019 |
| `src/errors.ts` | 2 | 3 | 0.0162 |
| `src/external.ts` | 6 | 1 | 0.0724 |
| `src/helpers/enumUtil.ts` | 0 | 1 | 0.0028 |
| `src/helpers/errorUtil.ts` | 0 | 1 | 0.0028 |
| `src/helpers/parseUtil.ts` | 4 | 3 | 0.0145 |
| `src/helpers/partialUtil.ts` | 1 | 1 | 0.0028 |
| `src/helpers/typeAliases.ts` | 0 | 3 | 0.0214 |
| `src/helpers/util.ts` | 0 | 35 | 0.0500 |
| `src/index.ts` | 1 | 66 | 0.0832 |
| `src/locales/en.ts` | 2 | 2 | 0.0116 |
| `src/standard-schema.ts` | 0 | 1 | 0.0028 |
| `src/types.ts` | 9 | 1 | 0.0119 |
| `static/android-chrome-192x192.png` | 0 | 0 | 0.0017 |
| `static/android-chrome-512x512.png` | 0 | 0 | 0.0017 |
| `static/apple-touch-icon.png` | 0 | 0 | 0.0017 |
| `static/browserconfig.xml` | 0 | 0 | 0.0017 |
| `static/favicon-16x16.png` | 0 | 0 | 0.0017 |
| `static/favicon-32x32.png` | 0 | 0 | 0.0017 |
| `static/favicon.ico` | 0 | 0 | 0.0017 |
| `static/moon.svg` | 0 | 0 | 0.0017 |
| `static/mstile-144x144.png` | 0 | 0 | 0.0017 |
| `static/mstile-150x150.png` | 0 | 0 | 0.0017 |
| `static/mstile-310x150.png` | 0 | 0 | 0.0017 |
| `static/mstile-310x310.png` | 0 | 0 | 0.0017 |
| `static/mstile-70x70.png` | 0 | 0 | 0.0017 |
| `static/safari-pinned-tab.svg` | 0 | 0 | 0.0017 |
| `static/site.webmanifest` | 0 | 0 | 0.0017 |
| `static/sun.svg` | 0 | 0 | 0.0017 |
| `tea.yaml` | 0 | 0 | 0.0017 |
| `tsconfig.json` | 0 | 0 | 0.0017 |
| `yarn.lock` | 0 | 0 | 0.0017 |

## External packages

- `@babel/core`
- `@babel/preset-env`
- `@babel/preset-typescript`
- `@jest/globals`
- `@rollup/plugin-typescript`
- `@standard-schema/spec`
- `@swc/core`
- `@swc/jest`
- `@types/benchmark`
- `@types/jest`
- `@types/node`
- `@typescript-eslint/eslint-plugin`
- `@typescript-eslint/parser`
- `babel-jest`
- `benchmark`
- `buffer`
- `dependency-cruiser`
- `eslint`
- `eslint-config-prettier`
- `eslint-plugin-ban`
- `eslint-plugin-import`
- `eslint-plugin-simple-import-sort`
- `eslint-plugin-unused-imports`
- `fs`
- `https:`
- `husky`
- `jest`
- `lint-staged`
- `netlify-cli`
- `nodemon`
- `path`
- `prettier`
- `pretty-quick`
- `rollup`
- `ts-jest`
- `ts-morph`
- `ts-node`
- `tslib`
- `tsx`
- `typescript`
- `vitest`

# Repository overview: zod

- Commit: `e30870369d5b8f31ff4d0130d4439fd997deb523`
- Generated: 2026-12-16T17:56:48.856325Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Extracted from the repository

> ✨ https://zod.dev ✨ (`README.md:5@e30870369d5b8f31ff4d0130d4439fd997deb523`)

### Languages

| Language | Tier | Files | LOC | Share |
|---|---|---|---|---|
| typescript | deep | 169 | 28037 | 71.9% |
| markdown | basic | 10 | 9288 | 23.8% |
| html | basic | 2 | 583 | 1.5% |
| javascript | deep | 5 | 510 | 1.3% |
| json | basic | 16 | 306 | 0.8% |
| yaml | basic | 6 | 231 | 0.6% |
| text | basic | 2 | 19 | 0.1% |
| gitignore | basic | 2 | 15 | 0.0% |
| ini | basic | 1 | 10 | 0.0% |
| xml | basic | 1 | 9 | 0.0% |
| shell | basic | 2 | 8 | 0.0% |

### Frameworks

- Jest (testing, `^29.3.1`) (`package.json:15@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- Vitest (testing, `^0.32.2`) (`package.json:48@e30870369d5b8f31ff4d0130d4439fd997deb523`)

### Major modules

- `deno/lib`: 83 files, layer hint tests, PageRank 0.4359
- `src`: 7 files, layer hint other, PageRank 0.2275
- `src/__tests__`: 62 files, layer hint tests, PageRank 0.1089
- `src/helpers`: 6 files, layer hint shared, PageRank 0.0944
- `.`: 35 files, layer hint other, PageRank 0.0591
- `static`: 16 files, layer hint other, PageRank 0.0270
- `configs`: 12 files, layer hint other, PageRank 0.0203
- `src/benchmarks`: 9 files, layer hint other, PageRank 0.0166
- `.github/workflows`: 3 files, layer hint other, PageRank 0.0051
- `.husky`: 3 files, layer hint other, PageRank 0.0051

### Important files

- `src/index.ts`: high PageRank (\#1); imported by 66 files
- `deno/lib/index.ts`: high PageRank (\#2); imported by 64 files
- `src/external.ts`: high PageRank (\#3); imported by 1 file
- `deno/lib/external.ts`: high PageRank (\#4); imported by 1 file
- `src/helpers/util.ts`: high PageRank (\#5); imported by 35 files
- `deno/lib/helpers/util.ts`: high PageRank (\#6); imported by 35 files
- `src/ZodError.ts`: high PageRank (\#7); imported by 8 files
- `deno/lib/ZodError.ts`: high PageRank (\#8); imported by 8 files
- `src/helpers/typeAliases.ts`: high PageRank (\#9); imported by 3 files
- `deno/lib/helpers/typeAliases.ts`: high PageRank (\#10); imported by 3 files

### Entry points

- package\_main: `./lib/index.js` (`package.json:9@e30870369d5b8f31ff4d0130d4439fd997deb523`) · declared value `./lib/index.js`

### External dependencies

- `@jest/globals` (npm, `^29.4.3`): imported by 59 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`, `src/__tests__/all-errors.test.ts:2@e30870369d5b8f31ff4d0130d4439fd997deb523`, `src/__tests__/anyunknown.test.ts:2@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `https:` (npm): imported by 57 file(s) (`deno/lib/__tests__/all-errors.test.ts:2@e30870369d5b8f31ff4d0130d4439fd997deb523`, `deno/lib/__tests__/anyunknown.test.ts:2@e30870369d5b8f31ff4d0130d4439fd997deb523`, `deno/lib/__tests__/array.test.ts:2@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `benchmark` (npm, `^2.1.4`): imported by 18 file(s) · devDependencies (`deno/lib/benchmarks/datetime.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`, `deno/lib/benchmarks/discriminatedUnion.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`, `deno/lib/benchmarks/index.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@standard-schema/spec` (npm, `^1.0.0-beta.4`): imported by 2 file(s) · devDependencies (`deno/lib/__tests__/standard-schema.test.ts:4@e30870369d5b8f31ff4d0130d4439fd997deb523`, `package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`, `src/__tests__/standard-schema.test.ts:3@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `buffer` (node): imported by 2 file(s) (`deno/lib/__tests__/string.test.ts:4@e30870369d5b8f31ff4d0130d4439fd997deb523`, `src/__tests__/string.test.ts:3@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@rollup/plugin-typescript` (npm, `^8.2.0`): imported by 1 file(s) · devDependencies (`configs/rollup.config.js:2@e30870369d5b8f31ff4d0130d4439fd997deb523`, `package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `fs` (node): imported by 1 file(s) (`deno-build.mjs:8@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `path` (node): imported by 1 file(s) (`deno-build.mjs:15@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `vitest` (npm, `^0.32.2`): imported by 1 file(s) · devDependencies (`configs/vitest.config.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`, `package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@babel/core` (npm, `^7.22.5`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@babel/preset-env` (npm, `^7.22.5`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@babel/preset-typescript` (npm, `^7.22.5`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@swc/core` (npm, `^1.3.66`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@swc/jest` (npm, `^0.2.26`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@types/benchmark` (npm, `^2.1.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@types/jest` (npm, `^29.2.2`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@types/node` (npm, `14`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@typescript-eslint/eslint-plugin` (npm, `^5.15.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `@typescript-eslint/parser` (npm, `^5.15.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `babel-jest` (npm, `^29.5.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `dependency-cruiser` (npm, `^9.19.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `eslint` (npm, `^8.11.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `eslint-config-prettier` (npm, `^8.5.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `eslint-plugin-ban` (npm, `^1.6.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `eslint-plugin-import` (npm, `^2.25.4`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `eslint-plugin-simple-import-sort` (npm, `^7.0.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `eslint-plugin-unused-imports` (npm, `^2.0.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `husky` (npm, `^7.0.4`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `jest` (npm, `^29.3.1`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `lint-staged` (npm, `^12.3.7`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `netlify-cli` (npm, `^17.26.2`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `nodemon` (npm, `^2.0.15`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `prettier` (npm, `^2.6.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `pretty-quick` (npm, `^3.1.3`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `rollup` (npm, `^2.70.1`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `ts-jest` (npm, `^29.1.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `ts-morph` (npm, `^14.0.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `ts-node` (npm, `^10.9.1`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `tslib` (npm, `^2.3.1`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `tsx` (npm, `^3.8.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)
- `typescript` (npm, `^5.0.0`): imported by 0 file(s) · devDependencies (`package.json@e30870369d5b8f31ff4d0130d4439fd997deb523`)

### Tests and configuration

- Test directories: `deno/lib/__tests__`, `src/__tests__`
- Config files: `.devcontainer/devcontainer.json`, `.editorconfig`, `.github/workflows/release-canary.yml`, `.github/workflows/release.yml`, `.github/workflows/test.yml`, `configs/babel.config.js`, `configs/tsconfig.base.json`, `configs/tsconfig.cjs.json`, `configs/tsconfig.esm.json`, `configs/tsconfig.test.json`, `configs/tsconfig.types.json`, `configs/vitest.config.ts`, `package.json`, `tsconfig.json`, `yarn.lock`

### Build and run instructions (as written; never executed)

- **Basic usage** (readme) (`README.md:664@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  import { z } from "zod";
  
  // creating a schema for strings
  const mySchema = z.string();
  
  // parsing
  mySchema.parse("tuna"); // => "tuna"
  mySchema.parse(12); // => throws ZodError
  
  // "safe" parsing (doesn't throw error if validation fails)
  mySchema.safeParse("tuna"); // => { success: true; data: "tuna" }
  mySchema.safeParse(12); // => { success: false; error: ZodError }
  ~~~

- **npm run prettier:check** (manifest_script) (`package.json:87@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  prettier --check src/**/*.ts deno/lib/**/*.ts *.md --no-error-on-unmatched-pattern
  ~~~

- **npm run prettier:fix** (manifest_script) (`package.json:88@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  prettier --write src/**/*.ts deno/lib/**/*.ts *.md --ignore-unknown --no-error-on-unmatched-pattern
  ~~~

- **npm run lint:check** (manifest_script) (`package.json:89@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  eslint --cache --ext .ts ./src
  ~~~

- **npm run lint:fix** (manifest_script) (`package.json:90@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  eslint --cache --fix --ext .ts ./src
  ~~~

- **npm run check** (manifest_script) (`package.json:91@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  yarn lint:check && yarn prettier:check
  ~~~

- **npm run fix** (manifest_script) (`package.json:92@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  yarn lint:fix && yarn prettier:fix
  ~~~

- **npm run clean** (manifest_script) (`package.json:93@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  rm -rf lib/* deno/lib/*
  ~~~

- **npm run build** (manifest_script) (`package.json:94@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  yarn run clean && npm run build:cjs && npm run build:esm && npm run build:deno
  ~~~

- **npm run build:deno** (manifest_script) (`package.json:95@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  node ./deno-build.mjs && cp ./README.md ./deno/lib
  ~~~

- **npm run build:esm** (manifest_script) (`package.json:96@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  rollup --config ./configs/rollup.config.js
  ~~~

- **npm run build:cjs** (manifest_script) (`package.json:97@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  tsc -p ./configs/tsconfig.cjs.json
  ~~~

- **npm run build:types** (manifest_script) (`package.json:98@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  tsc -p ./configs/tsconfig.types.json
  ~~~

- **npm run build:test** (manifest_script) (`package.json:99@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  tsc -p ./configs/tsconfig.test.json
  ~~~

- **npm run test:watch** (manifest_script) (`package.json:100@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  yarn test:ts-jest --watch
  ~~~

- **npm run test** (manifest_script) (`package.json:101@e30870369d5b8f31ff4d0130d4439fd997deb523`)

  ~~~text
  yarn test:ts-jest
  ~~~


### Import cycles

- 8 files: `deno/lib/ZodError.ts`, `deno/lib/errors.ts`, `deno/lib/external.ts`, `deno/lib/helpers/parseUtil.ts`, `deno/lib/helpers/partialUtil.ts`, `deno/lib/index.ts`, `deno/lib/locales/en.ts`, `deno/lib/types.ts`
- 8 files: `src/ZodError.ts`, `src/errors.ts`, `src/external.ts`, `src/helpers/parseUtil.ts`, `src/helpers/partialUtil.ts`, `src/index.ts`, `src/locales/en.ts`, `src/types.ts`

### Where to start reading

1. `src/index.ts`: Imported by 66 indexed file(s)
1. `deno/lib/index.ts`: Imported by 64 indexed file(s)
1. `src/external.ts`: Imported by 1 indexed file(s)
1. `deno/lib/external.ts`: Imported by 1 indexed file(s)
1. `src/helpers/util.ts`: Imported by 35 indexed file(s)

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._

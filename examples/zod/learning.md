# Learning guide: zod

- Commit: `e30870369d5b8f31ff4d0130d4439fd997deb523`
- Generated: 2026-12-16T17:56:54.466830Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

Level: beginner. Progress: 0 of 28 items.

## 1. Purpose (not started)

Objectives:

- Explain in one or two sentences what this repository is for.
- Name the places where a user or another program starts using it.

Reading order:

1. `README.md`: README: the project's own description
2. `package.json`: entry point
3. `deno/lib/index.ts`: one of the most central files
4. `src/index.ts`: one of the most central files
5. `src/external.ts`: one of the most central files

Quiz:

- Which files import \`deno/lib/index.ts\`? Select all that apply. (`deno/lib/ZodError.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`, `deno/lib/__tests__/crazySchema.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - src/\_\_tests\_\_/pipeline.test.ts
  - deno/lib/\_\_tests\_\_/parseUtil.test.ts
  - deno/lib/ZodError.ts
  - deno/lib/\_\_tests\_\_/crazySchema.ts
- Which files import \`src/index.ts\`? Select all that apply. (`src/ZodError.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`, `src/__tests__/crazySchema.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - deno/lib/\_\_tests\_\_/nullable.test.ts
  - src/\_\_tests\_\_/language-server.test.ts
  - src/ZodError.ts
  - src/\_\_tests\_\_/crazySchema.ts

## 2. Technology stack (not started)

Objectives:

- List the languages and main frameworks, and where each one is declared.
- Know which manifest or configuration file to open for each tool.

Reading order:

1. `package.json`: manifest or configuration file
2. `.devcontainer/devcontainer.json`: manifest or configuration file
3. `.editorconfig`: manifest or configuration file
4. `tsconfig.json`: manifest or configuration file
5. `yarn.lock`: manifest or configuration file
6. `configs/babel.config.js`: manifest or configuration file
7. `configs/tsconfig.base.json`: manifest or configuration file
8. `configs/tsconfig.cjs.json`: manifest or configuration file

Prerequisites (general knowledge):

- **Automated testing**: Tests call the code with known inputs and assert on the outputs, so regressions are caught automatically.
- **TypeScript types**: TypeScript adds static types to JavaScript; the compiler checks them and emits plain JavaScript.
- **Module dependency cycles**: When modules import each other in a cycle, none can be understood or changed alone.

## 3. Entry points (not started)

Objectives:

- Find every entry point: scripts, main functions, servers and endpoints.
- Explain what happens first when each entry point starts.

Reading order:

1. `package.json`: declared entry point

## 4. Major components (not started)

Objectives:

- Name the main subsystems and what each is responsible for.
- Describe which subsystems depend on which.

Reading order:

1. `src/benchmarks/datetime.ts`: most central file of subsystem src/benchmarks
2. `.dependency-cruiser.js`: most central file of subsystem .
3. `src/index.ts`: most central file of subsystem src
4. `src/helpers/util.ts`: most central file of subsystem src/helpers
5. `configs/rollup.config.js`: most central file of subsystem configs

Key symbols:

- `src/helpers/util.getParsedType` (function) `src/helpers/util.ts:166-220@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/helpers/util.util.objectValues` (function) `src/helpers/util.ts:42-46@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/helpers/util.util.assertNever` (function) `src/helpers/util.ts:11-13@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/helpers/util.util.joinValues` (function) `src/helpers/util.ts:82-89@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/helpers/util.util.getValidEnumValues` (function) `src/helpers/util.ts:31-40@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/helpers/util.objectUtil.mergeShapes` (function) `src/helpers/util.ts:127-132@e30870369d5b8f31ff4d0130d4439fd997deb523`

Exercises:

- (predict_impact) If the public interface of \`src/benchmarks/datetime.ts\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- What does \`src/helpers/util.util.getValidEnumValues\` call? (`src/helpers/util.ts:39@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - deno/lib/helpers/parseUtil.makeIssue
  - src/types.ZodEnum.enum
  - deno/lib/types.ZodEnum.Values
  - src/helpers/util.util.objectValues
- Which file imports \`src/benchmarks/datetime.ts\`? (`src/benchmarks/index.ts:3@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - deno/lib/benchmarks/realworld.ts
  - src/\_\_tests\_\_/catch.test.ts
  - deno/lib/\_\_tests\_\_/standard-schema.test.ts
  - src/benchmarks/index.ts

## 5. Core domain logic (not started)

Objectives:

- Identify the central types and functions of the problem domain.
- Explain the main rules the domain code enforces.

Reading order:

1. `src/index.ts`: domain logic (by layer hint and PageRank)
2. `src/external.ts`: domain logic (by layer hint and PageRank)
3. `src/ZodError.ts`: domain logic (by layer hint and PageRank)
4. `src/errors.ts`: domain logic (by layer hint and PageRank)
5. `src/types.ts`: domain logic (by layer hint and PageRank)
6. `src/helpers/util.ts`: domain logic (by layer hint and PageRank)
7. `src/helpers/typeAliases.ts`: domain logic (by layer hint and PageRank)
8. `src/helpers/parseUtil.ts`: domain logic (by layer hint and PageRank)

Key symbols:

- `src/types.ZodType.constructor` (method) `src/types.ts:451-482@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/types.ZodType` (class) `src/types.ts:169-577@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/types.ZodTypeDef` (interface) `src/types.ts:57-60@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/types.processCreateParams` (function) `src/types.ts:130-152@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/helpers/util.getParsedType` (function) `src/helpers/util.ts:166-220@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/types.ZodString._addCheck` (method) `src/types.ts:1095-1100@e30870369d5b8f31ff4d0130d4439fd997deb523`

Prerequisites (general knowledge):

- **TypeScript types**: TypeScript adds static types to JavaScript; the compiler checks them and emits plain JavaScript.

Exercises:

- (locate) Which file defines \`src/types.ZodType.constructor\`?
- (predict_impact) If the public interface of \`src/external.ts\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- What does \`src/types.ZodString.\_addCheck\` call? (`src/types.ts:1096@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - src/types.ZodString.nonempty
  - deno/lib/ZodError.ZodError.errors
  - src/types.ZodBranded.\_parse
  - src/types.ZodType.constructor
- Which file imports \`src/external.ts\`? (`src/index.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - src/helpers/partialUtil.ts
  - deno/lib/benchmarks/discriminatedUnion.ts
  - src/\_\_tests\_\_/safeparse.test.ts
  - src/index.ts

## 6. Key execution paths (not started)

Objectives:

- Trace a request or command from its entry point through the static call graph.
- Point out calls the static analysis could not resolve.

Reading order:

- nothing selected for this stage

## 7. Persistence and integrations (not started)

Objectives:

- Find where data is stored and loaded.
- List the external services and libraries the code talks to.

Reading order:

- nothing selected for this stage

## 8. Testing and error handling (not started)

Objectives:

- Find the tests and what they cover.
- Explain how errors are represented and reported.

Reading order:

1. `deno/lib/ZodError.ts`: defines ZodError
2. `src/ZodError.ts`: defines ZodError
3. `src/__tests__/object.test.ts`: test file
4. `src/__tests__/string.test.ts`: test file
5. `deno/lib/__tests__/object.test.ts`: test file
6. `deno/lib/__tests__/primitive.test.ts`: test file
7. `deno/lib/__tests__/string.test.ts`: test file

Key symbols:

- `deno/lib/ZodError.ZodError` (class) `deno/lib/ZodError.ts:200-323@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/ZodError.ZodError` (class) `src/ZodError.ts:200-323@e30870369d5b8f31ff4d0130d4439fd997deb523`

Prerequisites (general knowledge):

- **Automated testing**: Tests call the code with known inputs and assert on the outputs, so regressions are caught automatically.

Exercises:

- (locate) Which file defines \`deno/lib/ZodError.ZodError\`?

Quiz:

- Which files import \`deno/lib/ZodError.ts\`? Select all that apply. (`deno/lib/external.ts:6@e30870369d5b8f31ff4d0130d4439fd997deb523`, `deno/lib/errors.ts:2@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - src/benchmarks/realworld.ts
  - deno/lib/benchmarks/index.ts
  - deno/lib/errors.ts
  - deno/lib/external.ts
- Which files import \`src/ZodError.ts\`? Select all that apply. (`src/external.ts:6@e30870369d5b8f31ff4d0130d4439fd997deb523`, `src/errors.ts:2@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - src/\_\_tests\_\_/language-server.test.ts
  - deno/lib/\_\_tests\_\_/transformer.test.ts
  - src/external.ts
  - src/errors.ts

## 9. Important algorithms (not started)

Objectives:

- Read the largest and most central functions closely.
- Explain the algorithm each one implements and its cost.

Reading order:

1. `deno/lib/types.ts`: contains \_parse (large and central)
2. `deno/lib/locales/en.ts`: contains errorMap (large and central)
3. `src/types.ts`: contains \_parse (large and central)
4. `src/locales/en.ts`: contains errorMap (large and central)

Key symbols:

- `deno/lib/types.ZodString._parse` (method) `deno/lib/types.ts:774-1081@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/types.ZodString._parse` (method) `src/types.ts:774-1081@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `deno/lib/locales/en.errorMap` (function) `deno/lib/locales/en.ts:4-148@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/locales/en.errorMap` (function) `src/locales/en.ts:4-148@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `deno/lib/types.ZodEffects._parse` (method) `deno/lib/types.ts:4628-4751@e30870369d5b8f31ff4d0130d4439fd997deb523`

Exercises:

- (locate) Which file defines \`deno/lib/types.ZodString.\_parse\`?

Quiz:

- Which of these does \`deno/lib/types.ZodString.\_parse\` call? Select all that apply. (`deno/lib/types.ts:782@e30870369d5b8f31ff4d0130d4439fd997deb523`, `deno/lib/types.ts:781@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - src/types.ZodNumber.\_parse
  - src/ZodError.ZodError.constructor
  - deno/lib/helpers/parseUtil.addIssueToContext
  - deno/lib/types.ZodType.\_getOrReturnCtx
- Which of these does \`src/types.ZodString.\_parse\` call? Select all that apply. (`src/types.ts:782@e30870369d5b8f31ff4d0130d4439fd997deb523`, `src/types.ts:781@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - src/types.cleanParams
  - src/helpers/util.util.find
  - src/helpers/parseUtil.addIssueToContext
  - src/types.ZodType.\_getOrReturnCtx

## 10. Trade-offs (not started)

Objectives:

- Spot dependency cycles, layer crossings and highly coupled files.
- Discuss what these choices make easy and what they make hard.

Reading order:

1. `deno/lib/index.ts`: high betweenness: many dependency paths cross it
2. `deno/lib/external.ts`: in an import cycle of 8 files
3. `deno/lib/ZodError.ts`: in an import cycle of 8 files
4. `deno/lib/errors.ts`: in an import cycle of 8 files
5. `deno/lib/helpers/parseUtil.ts`: in an import cycle of 8 files
6. `src/index.ts`: high betweenness: many dependency paths cross it
7. `src/external.ts`: in an import cycle of 8 files
8. `src/ZodError.ts`: in an import cycle of 8 files

Key symbols:

- `deno/lib/helpers/parseUtil.addIssueToContext` (function) `deno/lib/helpers/parseUtil.ts:72-89@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `deno/lib/helpers/parseUtil.OK` (function) `deno/lib/helpers/parseUtil.ts:175-175@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `deno/lib/ZodError.ZodError.constructor` (method) `deno/lib/ZodError.ts:207-219@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `src/ZodError.ZodError.constructor` (method) `src/ZodError.ts:207-219@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `deno/lib/errors.getErrorMap` (function) `deno/lib/errors.ts:11-13@e30870369d5b8f31ff4d0130d4439fd997deb523`
- `deno/lib/helpers/parseUtil.makeIssue` (function) `deno/lib/helpers/parseUtil.ts:6-41@e30870369d5b8f31ff4d0130d4439fd997deb523`

Prerequisites (general knowledge):

- **Module dependency cycles**: When modules import each other in a cycle, none can be understood or changed alone.

Exercises:

- (predict_impact) If the public interface of \`deno/lib/external.ts\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- Which of these does \`deno/lib/helpers/parseUtil.addIssueToContext\` call? Select all that apply. (`deno/lib/helpers/parseUtil.ts:76@e30870369d5b8f31ff4d0130d4439fd997deb523`, `deno/lib/helpers/parseUtil.ts:77@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - deno/lib/types.ZodString.isURL
  - src/benchmarks/string.manual
  - deno/lib/helpers/parseUtil.makeIssue
  - deno/lib/errors.getErrorMap
- Which file imports \`deno/lib/external.ts\`? (`deno/lib/index.ts:1@e30870369d5b8f31ff4d0130d4439fd997deb523`)
  - deno/lib/\_\_tests\_\_/number.test.ts
  - deno/lib/\_\_tests\_\_/standard-schema.test.ts
  - deno/lib/\_\_tests\_\_/nan.test.ts
  - deno/lib/index.ts

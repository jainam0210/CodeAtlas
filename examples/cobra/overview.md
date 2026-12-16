# Repository overview: cobra

- Commit: `40b5bc1437a564fc795d388b23835e84f54cd1d1`
- Generated: 2026-12-16T17:57:02.189850Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Extracted from the repository

> Cobra is a library for creating powerful modern CLI applications. (`README.md:4@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

### Languages

| Language | Tier | Files | LOC | Share |
|---|---|---|---|---|
| go | standard | 36 | 14216 | 86.2% |
| markdown | basic | 16 | 1836 | 11.1% |
| yaml | basic | 6 | 228 | 1.4% |
| text | basic | 1 | 149 | 0.9% |
| gitignore | basic | 1 | 32 | 0.2% |
| makefile | basic | 1 | 25 | 0.1% |

### Frameworks

- none detected

### Major modules

- `.`: 39 files, layer hint other, PageRank 0.6396
- `site/content`: 13 files, layer hint other, PageRank 0.1721
- `doc`: 11 files, layer hint tests, PageRank 0.1486
- `.github/workflows`: 3 files, layer hint other, PageRank 0.0397

### Important files

- `active_help.go`: high PageRank (\#1); imported by 11 files
- `args.go`: high PageRank (\#2); imported by 11 files
- `bash_completions.go`: high PageRank (\#3); imported by 11 files
- `bash_completionsV2.go`: high PageRank (\#4); imported by 11 files
- `cobra.go`: high PageRank (\#5); imported by 11 files
- `command.go`: high PageRank (\#6); imported by 11 files
- `command_notwin.go`: high PageRank (\#7); imported by 11 files
- `command_win.go`: high PageRank (\#8); imported by 11 files
- `completions.go`: high PageRank (\#9); imported by 11 files
- `fish_completions.go`: high PageRank (\#10); imported by 11 files

### Entry points

- none detected

### External dependencies

- `github.com/spf13/pflag` (go, `v1.0.6`): imported by 8 file(s) (`bash_completions.go:25@40b5bc1437a564fc795d388b23835e84f54cd1d1`, `command.go:30@40b5bc1437a564fc795d388b23835e84f54cd1d1`, `command_test.go:27@40b5bc1437a564fc795d388b23835e84f54cd1d1`)
- `github.com/cpuguy83/go-md2man/v2/md2man` (go): imported by 1 file(s) (`doc/man_docs.go:28@40b5bc1437a564fc795d388b23835e84f54cd1d1`)
- `github.com/inconshreveable/mousetrap` (go, `v1.1.0`): imported by 1 file(s) (`command_win.go:25@40b5bc1437a564fc795d388b23835e84f54cd1d1`, `go.mod@40b5bc1437a564fc795d388b23835e84f54cd1d1`)
- `gopkg.in/yaml.v3` (go, `v3.0.1`): imported by 1 file(s) (`doc/yaml_docs.go:27@40b5bc1437a564fc795d388b23835e84f54cd1d1`, `go.mod@40b5bc1437a564fc795d388b23835e84f54cd1d1`)
- `github.com/cpuguy83/go-md2man/v2` (go, `v2.0.6`): imported by 0 file(s) (`go.mod@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

### Tests and configuration

- Test directories: `doc`
- Config files: `.github/workflows/labeler.yml`, `.github/workflows/size-labeler.yml`, `.github/workflows/test.yml`, `Makefile`, `go.mod`, `go.sum`

### Build and run instructions (as written; never executed)

- **Usage** (readme) (`README.md:96@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  go install github.com/spf13/cobra-cli@latest
  ~~~

- **make default** (makefile_target) (`Makefile:10@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  default: all
  ~~~

- **make all** (makefile_target) (`Makefile:12@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  all: fmt test
  ~~~

- **make fmt** (makefile_target) (`Makefile:14@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  $(info ******************** checking formatting ********************)
  @test -z $(shell gofmt -l $(SRC)) || (gofmt -d $(SRC); exit 1)
  ~~~

- **make lint** (makefile_target) (`Makefile:18@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  $(info ******************** running lint tools ********************)
  golangci-lint run -v
  ~~~

- **make test** (makefile_target) (`Makefile:22@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  $(info ******************** running tests ********************)
  go test -v ./...
  ~~~

- **make richtest** (makefile_target) (`Makefile:26@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  $(info ******************** running tests with kyoh86/richgo ********************)
  richgo test -v ./...
  ~~~

- **make install\_deps** (makefile_target) (`Makefile:30@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  $(info ******************** downloading dependencies ********************)
  go get -v ./...
  ~~~

- **make clean** (makefile_target) (`Makefile:34@40b5bc1437a564fc795d388b23835e84f54cd1d1`)

  ~~~text
  rm -rf $(BIN)
  ~~~


### Import cycles

- none

### Where to start reading

1. `active_help.go`: Imported by 11 indexed file(s)
1. `args.go`: Imported by 11 indexed file(s)
1. `bash_completions.go`: Imported by 11 indexed file(s)
1. `bash_completionsV2.go`: Imported by 11 indexed file(s)
1. `cobra.go`: Imported by 11 indexed file(s)

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._

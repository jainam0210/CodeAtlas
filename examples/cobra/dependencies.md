# Dependency data: cobra

- Commit: `40b5bc1437a564fc795d388b23835e84f54cd1d1`
- Generated: 2026-12-16T17:57:05.421040Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## File dependency graph (top 30 files by PageRank)

Solid arrows are confirmed imports, dotted arrows inferred ones.

```mermaid
graph LR
  n0["active_help.go"]
  n1["args.go"]
  n2["bash_completions.go"]
  n3["bash_completionsV2.go"]
  n4["cobra.go"]
  n5["command.go"]
  n6["command_notwin.go"]
  n7["command_win.go"]
  n8["completions.go"]
  n9["fish_completions.go"]
  n10["flag_groups.go"]
  n11["powershell_completions.go"]
  n12["shell_completions.go"]
  n13["zsh_completions.go"]
  n14["doc/man_docs.go"]
  n15["doc/md_docs.go"]
  n16["doc/rest_docs.go"]
  n17["doc/util.go"]
  n18["doc/yaml_docs.go"]
  n19[".github/dependabot.yml"]
  n20[".github/labeler.yml"]
  n21[".github/workflows/labeler.yml"]
  n22[".github/workflows/size-labeler.yml"]
  n23[".github/workflows/test.yml"]
  n24[".gitignore"]
  n25[".golangci.yml"]
  n26[".mailmap"]
  n27["CONDUCT.md"]
  n28["CONTRIBUTING.md"]
  n29["LICENSE.txt"]
  n14 --> n0
  n14 --> n1
  n14 --> n2
  n14 --> n3
  n14 --> n4
  n14 --> n5
  n14 --> n6
  n14 --> n7
  n14 --> n8
  n14 --> n9
  n14 --> n10
  n14 --> n11
  n14 --> n12
  n14 --> n13
  n15 --> n0
  n15 --> n1
  n15 --> n2
  n15 --> n3
  n15 --> n4
  n15 --> n5
  n15 --> n6
  n15 --> n7
  n15 --> n8
  n15 --> n9
  n15 --> n10
  n15 --> n11
  n15 --> n12
  n15 --> n13
  n16 --> n0
  n16 --> n1
  n16 --> n2
  n16 --> n3
  n16 --> n4
  n16 --> n5
  n16 --> n6
  n16 --> n7
  n16 --> n8
  n16 --> n9
  n16 --> n10
  n16 --> n11
  n16 --> n12
  n16 --> n13
  n17 --> n0
  n17 --> n1
  n17 --> n2
  n17 --> n3
  n17 --> n4
  n17 --> n5
  n17 --> n6
  n17 --> n7
  n17 --> n8
  n17 --> n9
  n17 --> n10
  n17 --> n11
  n17 --> n12
  n17 --> n13
  n18 --> n0
  n18 --> n1
  n18 --> n2
  n18 --> n3
  n18 --> n4
  n18 --> n5
  n18 --> n6
  n18 --> n7
  n18 --> n8
  n18 --> n9
  n18 --> n10
  n18 --> n11
  n18 --> n12
  n18 --> n13
```

## All files

| File | Imports | Imported by | PageRank |
|---|---|---|---|
| `.github/dependabot.yml` | 0 | 0 | 0.0132 |
| `.github/labeler.yml` | 0 | 0 | 0.0132 |
| `.github/workflows/labeler.yml` | 0 | 0 | 0.0132 |
| `.github/workflows/size-labeler.yml` | 0 | 0 | 0.0132 |
| `.github/workflows/test.yml` | 0 | 0 | 0.0132 |
| `.gitignore` | 0 | 0 | 0.0132 |
| `.golangci.yml` | 0 | 0 | 0.0132 |
| `.mailmap` | 0 | 0 | 0.0132 |
| `CONDUCT.md` | 0 | 0 | 0.0132 |
| `CONTRIBUTING.md` | 0 | 0 | 0.0132 |
| `LICENSE.txt` | 0 | 0 | 0.0132 |
| `MAINTAINERS` | 0 | 0 | 0.0132 |
| `Makefile` | 0 | 0 | 0.0132 |
| `README.md` | 0 | 0 | 0.0132 |
| `active_help.go` | 2 | 11 | 0.0220 |
| `active_help_test.go` | 4 | 0 | 0.0132 |
| `args.go` | 2 | 11 | 0.0220 |
| `args_test.go` | 3 | 0 | 0.0132 |
| `assets/CobraMain.png` | 0 | 0 | 0.0132 |
| `bash_completions.go` | 7 | 11 | 0.0220 |
| `bash_completionsV2.go` | 4 | 11 | 0.0220 |
| `bash_completionsV2_test.go` | 3 | 0 | 0.0132 |
| `bash_completions_test.go` | 7 | 0 | 0.0132 |
| `cobra.go` | 9 | 11 | 0.0220 |
| `cobra_test.go` | 7 | 0 | 0.0132 |
| `command.go` | 10 | 11 | 0.0220 |
| `command_notwin.go` | 0 | 11 | 0.0220 |
| `command_test.go` | 9 | 0 | 0.0132 |
| `command_win.go` | 4 | 11 | 0.0220 |
| `completions.go` | 7 | 11 | 0.0220 |
| `completions_test.go` | 7 | 0 | 0.0132 |
| `doc/cmd_test.go` | 16 | 0 | 0.0132 |
| `doc/man_docs.go` | 25 | 1 | 0.0138 |
| `doc/man_docs_test.go` | 21 | 0 | 0.0132 |
| `doc/man_examples_test.go` | 21 | 0 | 0.0132 |
| `doc/md_docs.go` | 22 | 1 | 0.0138 |
| `doc/md_docs_test.go` | 18 | 0 | 0.0132 |
| `doc/rest_docs.go` | 22 | 1 | 0.0138 |
| `doc/rest_docs_test.go` | 18 | 0 | 0.0132 |
| `doc/util.go` | 15 | 1 | 0.0138 |
| `doc/yaml_docs.go` | 22 | 1 | 0.0138 |
| `doc/yaml_docs_test.go` | 19 | 0 | 0.0132 |
| `fish_completions.go` | 5 | 11 | 0.0220 |
| `fish_completions_test.go` | 6 | 0 | 0.0132 |
| `flag_groups.go` | 4 | 11 | 0.0220 |
| `flag_groups_test.go` | 2 | 0 | 0.0132 |
| `go.mod` | 0 | 0 | 0.0132 |
| `go.sum` | 0 | 0 | 0.0132 |
| `powershell_completions.go` | 5 | 11 | 0.0220 |
| `powershell_completions_test.go` | 3 | 0 | 0.0132 |
| `shell_completions.go` | 1 | 11 | 0.0220 |
| `site/content/active_help.md` | 0 | 0 | 0.0132 |
| `site/content/completions/_index.md` | 0 | 0 | 0.0132 |
| `site/content/completions/bash.md` | 0 | 0 | 0.0132 |
| `site/content/completions/fish.md` | 0 | 0 | 0.0132 |
| `site/content/completions/powershell.md` | 0 | 0 | 0.0132 |
| `site/content/completions/zsh.md` | 0 | 0 | 0.0132 |
| `site/content/docgen/_index.md` | 0 | 0 | 0.0132 |
| `site/content/docgen/man.md` | 0 | 0 | 0.0132 |
| `site/content/docgen/md.md` | 0 | 0 | 0.0132 |
| `site/content/docgen/rest.md` | 0 | 0 | 0.0132 |
| `site/content/docgen/yaml.md` | 0 | 0 | 0.0132 |
| `site/content/projects_using_cobra.md` | 0 | 0 | 0.0132 |
| `site/content/user_guide.md` | 0 | 0 | 0.0132 |
| `zsh_completions.go` | 4 | 11 | 0.0220 |
| `zsh_completions_test.go` | 3 | 0 | 0.0132 |

## External packages

- `bufio`
- `bytes`
- `context`
- `errors`
- `fmt`
- `github.com/cpuguy83/go-md2man/v2`
- `github.com/cpuguy83/go-md2man/v2/md2man`
- `github.com/inconshreveable/mousetrap`
- `github.com/spf13/pflag`
- `gopkg.in/yaml.v3`
- `io`
- `os`
- `os/exec`
- `path/filepath`
- `reflect`
- `regexp`
- `runtime`
- `sort`
- `strconv`
- `strings`
- `sync`
- `testing`
- `text/template`
- `time`
- `unicode`

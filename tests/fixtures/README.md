# Test fixtures

Each directory under `repos/` is a small repository used as **data** by the tests.
CodeAtlas never executes, installs or builds them (CLAUDE.md §3), and neither do the tests.
Several files exist only to prove that: `rscli/build.rs` panics and `pyshop/scripts/deploy`
is a shell script.

Hostile inputs (symlinks out of the root, traversal names, oversized and binary files) and
files that `.gitignore` would keep out of a commit (`.env`, `node_modules/`, `dist/`, ignored
build output) are created at test time in a temporary copy (`tests/helpers.py`).

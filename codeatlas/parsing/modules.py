"""Module naming per language (SPEC §6.3).

Module names depend only on a file's own path plus the explicit parse context (Go module
path, Rust crate). They never depend on which other files exist, so adding or deleting a
file cannot silently change the qualified names stored for unchanged files (§9.4).
"""

from __future__ import annotations

PY_SUFFIXES = (".py", ".pyi", ".pyw")
TS_SUFFIXES = (".d.ts", ".tsx", ".ts", ".mts", ".cts", ".jsx", ".js", ".mjs", ".cjs")


def strip_suffix(path: str, suffixes: tuple[str, ...]) -> str:
    for suffix in suffixes:
        if path.endswith(suffix):
            return path[: -len(suffix)]
    return path


def python_module(path: str) -> str:
    """``src/pkg/a.py`` -> ``pkg.a``; ``pkg/__init__.py`` -> ``pkg``.

    A leading ``src/`` directory (src layout) is not part of the import name.
    """
    stem = strip_suffix(path, PY_SUFFIXES)
    parts = stem.split("/")
    if len(parts) > 1 and parts[0] == "src":
        parts = parts[1:]
    if len(parts) > 1 and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def python_module_parts(path: str) -> list[str]:
    """Dotted parts of the file's full path (no src stripping), ``__init__`` dropped."""
    parts = strip_suffix(path, PY_SUFFIXES).split("/")
    if len(parts) > 1 and parts[-1] == "__init__":
        parts = parts[:-1]
    return parts


def python_package_dir(path: str) -> str:
    """Directory that relative imports in ``path`` start from (the file's package)."""
    return path.rsplit("/", 1)[0] if "/" in path else ""


def ts_module(path: str) -> str:
    """TS/JS: repo-relative path without extension."""
    return strip_suffix(path, TS_SUFFIXES)


def go_package_path(path: str, context: dict[str, str]) -> str:
    """Import path of the file's package: go.mod module path + directory relative to the
    go.mod directory; without a go.mod, the repo-relative directory."""
    directory = path.rsplit("/", 1)[0] if "/" in path else ""
    module = context.get("go_module")
    mod_dir = context.get("go_mod_dir", "")
    if module:
        rel = directory[len(mod_dir) :].lstrip("/") if directory.startswith(mod_dir) else directory
        return f"{module}/{rel}" if rel else module
    return directory or "."


def rust_module(path: str, context: dict[str, str]) -> str:
    """``<crate>::a::b`` for ``<crate root>/src/a/b.rs`` (``mod.rs``/``lib.rs``/``main.rs``
    name their directory)."""
    crate = context.get("rust_crate", "crate")
    src_dir = context.get("rust_src_dir", "")
    rel = path[len(src_dir) :].lstrip("/") if src_dir and path.startswith(src_dir) else path
    parts = strip_suffix(rel, (".rs",)).split("/")
    if parts and parts[-1] in ("mod", "lib", "main"):
        parts = parts[:-1]
    return "::".join([crate, *[p for p in parts if p]])


def c_module(path: str) -> str:
    """C/C++: the file path (qualified names are ``file::name``)."""
    return path

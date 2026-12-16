"""Manifest and configuration extraction (SPEC §6.4, §7.5, §12), as data only.

Manifests are read as JSON/JSONC/TOML/text; nothing in them is ever executed. The
results go into ``FileFacts.config`` (and ``entry_points``) so resolution can use them
without touching the file system.
"""

from __future__ import annotations

import json
import re
import tomllib
from typing import Any

from codeatlas.parsing.facts import EntryFact, FileFacts

_REQ_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$")
_GO_REQUIRE = re.compile(r"^\s*([^\s/]+(?:/[^\s]+)*)\s+(v[^\s]+)")
_TSCONFIG = re.compile(r"^(tsconfig(\..+)?|jsconfig)\.json$")


def config_kind(path: str) -> str | None:
    """Which extractor handles this file (by base name), or None."""
    name = path.rsplit("/", 1)[-1]
    lowered = name.lower()
    if name == "package.json":
        return "package.json"
    if _TSCONFIG.match(name):
        return "tsconfig"
    if name == "go.mod":
        return "go.mod"
    if name == "Cargo.toml":
        return "cargo"
    if name == "pyproject.toml":
        return "pyproject"
    if lowered.startswith("requirements") and lowered.endswith((".txt", ".in")):
        return "requirements"
    if (
        name in ("Dockerfile", "Containerfile")
        or name.startswith("Dockerfile.")
        or lowered.endswith(".dockerfile")
    ):
        return "dockerfile"
    return None


def strip_jsonc(text: str) -> str:
    """Remove ``//`` and ``/* */`` comments and trailing commas outside strings."""
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end == -1 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(ch)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def _dep_names(section: Any) -> dict[str, str]:
    if not isinstance(section, dict):
        return {}
    out: dict[str, str] = {}
    for name, spec in section.items():
        if isinstance(spec, str):
            out[str(name)] = spec
        elif isinstance(spec, dict):
            out[str(name)] = str(spec.get("version", "")) or ("path" if "path" in spec else "")
        else:
            out[str(name)] = ""
    return out


def _pep508(lines: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "git+", "http:", "https:", "file:", ".")):
            continue
        m = _REQ_NAME.match(line.split(";", 1)[0])
        if m:
            out[m.group(1).lower().replace("_", "-")] = m.group(3).strip()
    return out


def _line_of(text: str, needle: str) -> int:
    idx = text.find(needle)
    return text.count("\n", 0, idx) + 1 if idx >= 0 else 1


def _toml_key_line(text: str, key: str) -> int:
    """Line of ``key = ...`` (bare or quoted key); falls back to the first mention."""
    m = re.search(rf"(?m)^[ \t]*[\"']?{re.escape(key)}[\"']?[ \t]*=", text)
    return text.count("\n", 0, m.start()) + 1 if m else _line_of(text, key)


def extract_config(path: str, source: bytes, language: str | None) -> FileFacts:
    kind = config_kind(path) or ""
    facts = FileFacts(path=path, language=language or "text", module=path)
    text = source.decode("utf-8", "replace")
    try:
        data = _extract(kind, path, text, facts)
    except (ValueError, tomllib.TOMLDecodeError, TypeError, AttributeError) as exc:
        facts.parse_status = "error"
        facts.parse_error = f"could not read {kind or 'config'}: {str(exc)[:200]}"
        return facts
    facts.config = {"kind": kind, **data}
    return facts


def _extract(kind: str, path: str, text: str, facts: FileFacts) -> dict[str, Any]:
    if kind == "package.json":
        raw = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError("package.json is not an object")
        deps: dict[str, str] = {}
        scopes: dict[str, list[str]] = {}
        for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            for name, version in _dep_names(raw.get(key)).items():
                deps.setdefault(name, version)
                scopes.setdefault(name, []).append(key)
        bin_field = raw.get("bin")
        bins = {raw.get("name", "bin"): bin_field} if isinstance(bin_field, str) else bin_field
        if isinstance(bins, dict):
            for name, target in sorted(bins.items()):
                facts.entry_points.append(
                    EntryFact("package_bin", str(name), _line_of(text, '"bin"'), str(target))
                )
        if isinstance(raw.get("main"), str):
            facts.entry_points.append(
                EntryFact("package_main", raw["main"], _line_of(text, '"main"'), raw["main"])
            )
        scripts: dict[str, Any] = raw["scripts"] if isinstance(raw.get("scripts"), dict) else {}
        if isinstance(scripts.get("start"), str):
            facts.entry_points.append(
                EntryFact("package_start", "npm start", _line_of(text, '"start"'), scripts["start"])
            )
        workspaces = raw.get("workspaces")
        if isinstance(workspaces, dict):
            workspaces = workspaces.get("packages")
        exports = raw.get("exports")
        export_root: str | None = None
        if isinstance(exports, str):
            export_root = exports
        elif isinstance(exports, dict):
            dot = exports.get(".", exports)
            if isinstance(dot, str):
                export_root = dot
            elif isinstance(dot, dict):
                for cond in ("types", "import", "default", "require"):
                    if isinstance(dot.get(cond), str):
                        export_root = dot[cond]
                        break
        return {
            "name": raw.get("name") if isinstance(raw.get("name"), str) else None,
            "main": raw.get("main") if isinstance(raw.get("main"), str) else None,
            "types": (raw.get("types") or raw.get("typings"))
            if isinstance(raw.get("types") or raw.get("typings"), str)
            else None,
            "module": raw.get("module") if isinstance(raw.get("module"), str) else None,
            "exports": export_root,
            "workspaces": [w for w in workspaces if isinstance(w, str)]
            if isinstance(workspaces, list)
            else [],
            "dependencies": deps,
            "dependency_scopes": scopes,
            "scripts": {k: v for k, v in scripts.items() if isinstance(v, str)},
        }
    if kind == "tsconfig":
        raw = json.loads(strip_jsonc(text) or "{}")
        options = raw.get("compilerOptions", {}) if isinstance(raw, dict) else {}
        paths = options.get("paths", {}) if isinstance(options, dict) else {}
        return {
            "extends": raw.get("extends") if isinstance(raw.get("extends"), str) else None,
            "baseUrl": options.get("baseUrl") if isinstance(options.get("baseUrl"), str) else None,
            "paths": {
                k: [t for t in v if isinstance(t, str)]
                for k, v in (paths.items() if isinstance(paths, dict) else [])
                if isinstance(v, list)
            },
        }
    if kind == "go.mod":
        module = None
        requires: dict[str, str] = {}
        in_block = False
        for line in text.splitlines():
            stripped = line.split("//", 1)[0].strip()
            if stripped.startswith("module "):
                module = stripped.split(None, 1)[1].strip().strip('"')
            elif stripped.startswith("require ("):
                in_block = True
            elif in_block and stripped == ")":
                in_block = False
            elif in_block or stripped.startswith("require "):
                m = _GO_REQUIRE.match(stripped.removeprefix("require "))
                if m:
                    requires[m.group(1)] = m.group(2)
        return {"module": module, "dependencies": requires}
    if kind == "cargo":
        raw = tomllib.loads(text)
        package: dict[str, Any] = raw["package"] if isinstance(raw.get("package"), dict) else {}
        cargo_deps: dict[str, str] = {}
        for key in ("dependencies", "dev-dependencies", "build-dependencies"):
            cargo_deps.update(_dep_names(raw.get(key)))
        cargo_bins: list[Any] = raw["bin"] if isinstance(raw.get("bin"), list) else []
        for b in cargo_bins:
            if isinstance(b, dict) and isinstance(b.get("name"), str):
                facts.entry_points.append(
                    EntryFact("rust_bin", b["name"], _line_of(text, "[[bin]]"), b.get("path"))
                )
        lib: dict[str, Any] = raw["lib"] if isinstance(raw.get("lib"), dict) else {}
        workspace: dict[str, Any] = (
            raw["workspace"] if isinstance(raw.get("workspace"), dict) else {}
        )
        return {
            "name": package.get("name") if isinstance(package.get("name"), str) else None,
            "lib_name": lib.get("name") if isinstance(lib.get("name"), str) else None,
            "dependencies": cargo_deps,
            "workspace_members": [m for m in workspace.get("members", []) if isinstance(m, str)],
        }
    if kind == "pyproject":
        raw = tomllib.loads(text)
        project: dict[str, Any] = raw["project"] if isinstance(raw.get("project"), dict) else {}
        py_deps = _pep508([d for d in project.get("dependencies", []) if isinstance(d, str)])
        optional = project.get("optional-dependencies", {})
        if isinstance(optional, dict):
            for group in optional.values():
                if isinstance(group, list):
                    py_deps.update(_pep508([d for d in group if isinstance(d, str)]))
        tool: dict[str, Any] = raw["tool"] if isinstance(raw.get("tool"), dict) else {}
        poetry: dict[str, Any] = tool["poetry"] if isinstance(tool.get("poetry"), dict) else {}
        for name, spec in _dep_names(poetry.get("dependencies")).items():
            if name.lower() != "python":
                py_deps[name.lower()] = spec
        py_scripts: dict[str, str] = {}
        for section in (project.get("scripts"), poetry.get("scripts")):
            if isinstance(section, dict):
                py_scripts.update(
                    {str(k): str(v) for k, v in section.items() if isinstance(v, str)}
                )
        for name, target in sorted(py_scripts.items()):
            facts.entry_points.append(
                EntryFact("project_script", name, _toml_key_line(text, name), target)
            )
        return {
            "name": project.get("name") or poetry.get("name"),
            "dependencies": py_deps,
            "scripts": py_scripts,
        }
    if kind == "requirements":
        return {"dependencies": _pep508(text.splitlines())}
    if kind == "dockerfile":
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            upper = stripped.upper()
            if upper.startswith(("CMD ", "ENTRYPOINT ")):
                instr, _, rest = stripped.partition(" ")
                facts.entry_points.append(
                    EntryFact("dockerfile", f"{path} {instr.upper()}", i, rest.strip()[:500])
                )
        return {}
    return {}

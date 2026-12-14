"""Language detection by extension, file name and shebang, with tiers from SPEC D2.

This table is the single source for detection; ``codeatlas.resolve.registry`` combines it
with the per-language feature support to build the ``/api/languages`` matrix.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

type TierName = Literal["deep", "standard", "basic"]


@dataclass(frozen=True, slots=True)
class LanguageSpec:
    name: str
    tier: TierName
    extensions: tuple[str, ...] = ()
    filenames: tuple[str, ...] = ()
    #: Interpreter names recognised in a ``#!`` line.
    shebangs: tuple[str, ...] = ()
    #: tree-sitter grammar name for Deep/Standard languages.
    grammar: str | None = None


LANGUAGES: tuple[LanguageSpec, ...] = (
    # Deep
    LanguageSpec("python", "deep", (".py", ".pyi", ".pyw"), (), ("python", "python3"), "python"),
    LanguageSpec("typescript", "deep", (".ts", ".tsx", ".mts", ".cts"), (), (), "typescript"),
    LanguageSpec(
        "javascript", "deep", (".js", ".jsx", ".mjs", ".cjs"), (), ("node",), "javascript"
    ),
    # Standard
    LanguageSpec("go", "standard", (".go",), (), (), "go"),
    LanguageSpec("java", "standard", (".java",), (), (), "java"),
    LanguageSpec("kotlin", "standard", (".kt", ".kts"), (), (), "kotlin"),
    LanguageSpec("rust", "standard", (".rs",), (), (), "rust"),
    LanguageSpec("c", "standard", (".c", ".h"), (), (), "c"),
    LanguageSpec(
        "cpp", "standard", (".cc", ".cpp", ".cxx", ".c++", ".hpp", ".hh", ".hxx"), (), (), "cpp"
    ),
    # Basic: browsable, chunked and searchable, no symbols or edges.
    LanguageSpec("markdown", "basic", (".md", ".markdown", ".mdx")),
    LanguageSpec("restructuredtext", "basic", (".rst",)),
    LanguageSpec("text", "basic", (".txt",), ("LICENSE", "COPYING", "AUTHORS", "NOTICE")),
    LanguageSpec("yaml", "basic", (".yml", ".yaml")),
    LanguageSpec("toml", "basic", (".toml",), ("Pipfile",)),
    LanguageSpec("json", "basic", (".json", ".jsonc", ".json5")),
    LanguageSpec("ini", "basic", (".ini", ".cfg", ".conf", ".properties"), (".editorconfig",)),
    LanguageSpec("xml", "basic", (".xml", ".xsd", ".xsl", ".plist", ".csproj")),
    LanguageSpec("sql", "basic", (".sql",)),
    LanguageSpec(
        "shell",
        "basic",
        (".sh", ".bash", ".zsh", ".fish"),
        (),
        ("sh", "bash", "zsh", "dash", "fish"),
    ),
    LanguageSpec("powershell", "basic", (".ps1", ".psm1")),
    LanguageSpec("batch", "basic", (".bat", ".cmd")),
    LanguageSpec("dockerfile", "basic", (".dockerfile",), ("Dockerfile", "Containerfile")),
    LanguageSpec("makefile", "basic", (".mk",), ("Makefile", "makefile", "GNUmakefile")),
    LanguageSpec("cmake", "basic", (".cmake",), ("CMakeLists.txt",)),
    LanguageSpec("html", "basic", (".html", ".htm")),
    LanguageSpec("css", "basic", (".css", ".scss", ".sass", ".less")),
    LanguageSpec("vue", "basic", (".vue",)),
    LanguageSpec("svelte", "basic", (".svelte",)),
    LanguageSpec("ruby", "basic", (".rb", ".rake"), ("Gemfile", "Rakefile"), ("ruby",)),
    LanguageSpec("php", "basic", (".php",), (), ("php",)),
    LanguageSpec("csharp", "basic", (".cs",)),
    LanguageSpec("swift", "basic", (".swift",)),
    LanguageSpec("scala", "basic", (".scala", ".sc")),
    LanguageSpec("lua", "basic", (".lua",), (), ("lua",)),
    LanguageSpec("perl", "basic", (".pl", ".pm"), (), ("perl",)),
    LanguageSpec("r", "basic", (".r", ".R")),
    LanguageSpec("dart", "basic", (".dart",)),
    LanguageSpec("elixir", "basic", (".ex", ".exs")),
    LanguageSpec("haskell", "basic", (".hs",)),
    LanguageSpec("protobuf", "basic", (".proto",)),
    LanguageSpec("graphql", "basic", (".graphql", ".gql")),
    LanguageSpec("terraform", "basic", (".tf", ".tfvars", ".hcl")),
    LanguageSpec("gradle", "basic", (".gradle",)),
    LanguageSpec("groovy", "basic", (".groovy",)),
    LanguageSpec("env", "basic", (), (".env",)),
    LanguageSpec("gitignore", "basic", (), (".gitignore", ".dockerignore", ".gitattributes")),
)

BY_NAME: dict[str, LanguageSpec] = {spec.name: spec for spec in LANGUAGES}
_BY_EXT: dict[str, LanguageSpec] = {}
_BY_FILENAME: dict[str, LanguageSpec] = {}
_BY_SHEBANG: dict[str, LanguageSpec] = {}
for _spec in LANGUAGES:
    for _ext in _spec.extensions:
        _BY_EXT.setdefault(_ext.lower(), _spec)
    for _fn in _spec.filenames:
        _BY_FILENAME.setdefault(_fn, _spec)
    for _sb in _spec.shebangs:
        _BY_SHEBANG.setdefault(_sb, _spec)

_SHEBANG_RE = re.compile(rb"^#!\s*(?:/usr/bin/env\s+(?:-\S+\s+)*)?(\S+)")


def _shebang_language(head: bytes) -> LanguageSpec | None:
    match = _SHEBANG_RE.match(head)
    if not match:
        return None
    interpreter = match.group(1).decode("latin-1").rsplit("/", 1)[-1]
    interpreter = re.sub(r"[\d.]+$", "", interpreter) or interpreter
    return _BY_SHEBANG.get(interpreter) or _BY_SHEBANG.get(interpreter + "3")


def detect_language(path: str, head: bytes = b"") -> LanguageSpec | None:
    """Detect the language of a repo-relative path. ``head`` is the start of the file,
    used for shebang detection when the name is not conclusive."""
    name = path.rsplit("/", 1)[-1]
    if name in _BY_FILENAME:
        return _BY_FILENAME[name]
    if name.startswith(".env"):
        return BY_NAME["env"]
    if name.startswith("Dockerfile.") or name.endswith(".Dockerfile"):
        return BY_NAME["dockerfile"]
    lowered = name.lower()
    if lowered.startswith("requirements") and lowered.endswith((".txt", ".in")):
        return BY_NAME["text"]
    dot = name.rfind(".")
    if dot > 0:
        spec = _BY_EXT.get(name[dot:].lower())
        if spec is not None:
            return spec
    if head.startswith(b"#!"):
        return _shebang_language(head[:200])
    return None


def tier_of(language: str | None) -> TierName:
    if language is None:
        return "basic"
    spec = BY_NAME.get(language)
    return spec.tier if spec else "basic"


def grammar_for(language: str, path: str) -> str | None:
    """tree-sitter grammar for a file: TSX files use the ``tsx`` grammar."""
    spec = BY_NAME.get(language)
    if spec is None or spec.grammar is None:
        return None
    if language == "typescript" and path.endswith(".tsx"):
        return "tsx"
    return spec.grammar

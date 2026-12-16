"""The documentation stays true where a test can check it: generated tables, links, images."""

from __future__ import annotations

import re
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = sorted(
    [
        ROOT / "README.md",
        ROOT / "examples" / "README.md",
        ROOT / "evals" / "README.md",
        ROOT / "benchmarks" / "README.md",
        *(ROOT / "docs").rglob("*.md"),
    ]
)
_FENCE = re.compile(r"^```.*?^```", re.M | re.S)
_LINK = re.compile(r"\]\(([^)\s]+)\)")


def _slugs(path: Path) -> set[str]:
    """Anchors that GitHub gives the headings of a Markdown file."""
    text = _FENCE.sub("", path.read_text(encoding="utf-8"))
    slugs: set[str] = set()
    for heading in re.findall(r"^#{1,6} +(.+)$", text, re.M):
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).strip().lower()
        slug = re.sub(r"[^\w\- ]", "", plain).replace(" ", "-")
        n = 1
        unique = slug
        while unique in slugs:
            unique = f"{slug}-{n}"
            n += 1
        slugs.add(unique)
    return slugs


def test_readme_language_matrix_matches_the_resolver_registry() -> None:
    script = runpy.run_path(str(ROOT / "scripts" / "gen_language_matrix.py"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert script["replace"](readme) == readme, "run: uv run python scripts/gen_language_matrix.py"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_and_anchors_exist(doc: Path) -> None:
    broken = []
    for target in _LINK.findall(_FENCE.sub("", doc.read_text(encoding="utf-8"))):
        if re.match(r"[a-z]+:", target):
            continue
        name, _, anchor = target.partition("#")
        path = (doc.parent / name).resolve() if name else doc
        if not path.exists() or (anchor and path.suffix == ".md" and anchor not in _slugs(path)):
            broken.append(target)
    assert broken == []


def test_source_files_named_in_the_docs_exist() -> None:
    named = re.compile(r"`((?:codeatlas|frontend/src|tests|evals|scripts|benchmarks)/[\w./-]+)`")
    missing = set()
    # Records of earlier steps describe the repository as it was then.
    for doc in set(DOCS) - {ROOT / "docs" / n for n in ("REVIEW.md", "TEST_VALIDATION.md")}:
        for name in named.findall(doc.read_text(encoding="utf-8")):
            # Built or written at run time, so absent from a fresh checkout.
            if not name.startswith("codeatlas/server/static") and not (ROOT / name).exists():
                missing.add(f"{doc.relative_to(ROOT)}: {name}")
    assert missing == set()

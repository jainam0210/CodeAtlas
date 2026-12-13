"""API model invariants: request validators and enum parity with SQL CHECK constraints."""

from __future__ import annotations

import re
from importlib import resources
from typing import Any, get_args

import pytest
from pydantic import ValidationError

from codeatlas.server.models import common
from codeatlas.server.models.ai import ConsentRequest, ExplainRequest
from codeatlas.server.models.learning import RatingRequest
from codeatlas.server.models.repos import CreateRepoRequest

_TABLE_RE = re.compile(r"CREATE TABLE (\w+) \((.*?)\n\)", re.S)
_CHECK_RE = re.compile(r"CHECK \((\w+) IN \(([^)]*)\)\)")


def _checks(kind: str) -> dict[tuple[str, str], set[str]]:
    sql = "\n".join(
        f.read_text("utf-8")
        for f in resources.files("codeatlas.store").joinpath("migrations", kind).iterdir()
        if f.name.endswith(".sql")
    )
    out: dict[tuple[str, str], set[str]] = {}
    for table, body in _TABLE_RE.findall(sql):
        for column, values in _CHECK_RE.findall(body):
            parsed = {v.strip().strip("'") for v in values.split(",")}
            if parsed != {"0", "1"}:
                out[(table, column)] = parsed
    return out


PARITY: list[tuple[str, str, str, Any]] = [
    ("app", "repos", "source_kind", common.SourceKind),
    ("app", "repos", "status", common.RepoStatus),
    ("app", "index_runs", "kind", common.RunKind),
    ("app", "index_runs", "status", common.JobStatus),
    ("app", "index_runs", "phase", common.JobPhase),
    ("app", "ai_usage", "status", common.AiUsageStatus),
    ("index", "files", "tier", common.Tier),
    ("index", "files", "parse_status", common.ParseStatus),
    ("index", "symbols", "kind", common.SymbolKind),
    ("index", "edges", "type", common.EdgeType),
    ("index", "edges", "src_kind", common.NodeKind),
    ("index", "edges", "dst_kind", common.NodeKind),
    ("index", "edges", "confidence", common.Confidence),
    ("index", "git_file_changes", "change_type", common.ChangeType),
    ("index", "learning_progress", "kind", common.ProgressKind),
    ("index", "learning_progress", "status", common.ProgressStatus),
]


@pytest.mark.parametrize(("db", "table", "column", "literal"), PARITY)
def test_enum_matches_sql_check(db: str, table: str, column: str, literal: Any) -> None:
    assert _checks(db)[(table, column)] == set(get_args(literal.__value__))


def test_every_sql_enum_has_a_literal() -> None:
    covered = {(db, t, c) for db, t, c, _ in PARITY}
    found = {(db, t, c) for db in ("app", "index") for (t, c) in _checks(db)}
    assert found == covered


def test_create_repo_requires_exactly_one_source() -> None:
    CreateRepoRequest(url="https://github.com/a/b")
    CreateRepoRequest(path="/home/me/project")
    CreateRepoRequest(url="https://github.com/a/b", branch="dev")
    with pytest.raises(ValidationError, match="exactly one"):
        CreateRepoRequest()
    with pytest.raises(ValidationError, match="exactly one"):
        CreateRepoRequest(url="https://github.com/a/b", path="/x")
    with pytest.raises(ValidationError, match="URL imports only"):
        CreateRepoRequest(path="/x", branch="main")


def test_unknown_fields_rejected() -> None:
    with pytest.raises(ValidationError):
        CreateRepoRequest.model_validate({"url": "https://github.com/a/b", "token": "secret"})


def test_explain_requires_exactly_one_target() -> None:
    ExplainRequest(stage_id="purpose")
    with pytest.raises(ValidationError):
        ExplainRequest()
    with pytest.raises(ValidationError):
        ExplainRequest(path="a.py", symbol_id=3)


def test_consent_grant_needs_provider() -> None:
    ConsentRequest(granted=False)
    ConsentRequest(granted=True, provider="groq", model="llama")
    with pytest.raises(ValidationError, match="provider"):
        ConsentRequest(granted=True)


@pytest.mark.parametrize("rating", [0, 6])
def test_rating_bounds(rating: int) -> None:
    with pytest.raises(ValidationError):
        RatingRequest(question_id="q", rating=rating)

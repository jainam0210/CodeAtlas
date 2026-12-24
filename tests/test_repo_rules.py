"""Repository-level rules from SPEC §2 (D7) and §22."""

import runpy
import tomllib
from pathlib import Path

from codeatlas.gitinfo.runner import SANDBOX_FLAGS

ROOT = Path(__file__).resolve().parent.parent


def test_agent_rule_files_identical() -> None:
    claude = (ROOT / "CLAUDE.md").read_text("utf-8")
    agents = (ROOT / "AGENTS.md").read_text("utf-8")
    assert claude == agents, "CLAUDE.md and AGENTS.md must stay identical"


def test_licence_is_mit_everywhere() -> None:
    assert (ROOT / "LICENSE").read_text("utf-8").startswith("MIT License\n")
    assert "[MIT License](LICENSE)" in (ROOT / "README.md").read_text("utf-8")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    assert project["license"] == "MIT"
    assert project["license-files"] == ["LICENSE"]


def test_evaluation_runners_use_the_same_git_sandbox() -> None:
    """``evals/`` only uses the installed CLI, so it keeps its own copy of the flags. A flag
    added to one and not the other would leave the runners less protected."""
    evals = runpy.run_path(str(ROOT / "evals" / "common.py"))
    assert evals["GIT_FLAGS"] == SANDBOX_FLAGS
    assert "log.showSignature=false" in evals["GIT_FLAGS"]

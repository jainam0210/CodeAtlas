"""Repository-level rules from SPEC §2 (D7) and §22."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_agent_rule_files_identical() -> None:
    claude = (ROOT / "CLAUDE.md").read_text("utf-8")
    agents = (ROOT / "AGENTS.md").read_text("utf-8")
    assert claude == agents, "CLAUDE.md and AGENTS.md must stay identical"


def test_no_licence_file() -> None:
    names = {p.name.upper() for p in ROOT.iterdir()}
    assert not names & {"LICENSE", "LICENSE.MD", "LICENSE.TXT", "LICENCE", "COPYING"}

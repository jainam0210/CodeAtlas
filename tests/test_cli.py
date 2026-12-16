import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, get_args

import pytest
import uvicorn
from conftest import CliInvoker, normalise_output
from helpers import copy_fixture

from codeatlas import __version__
from codeatlas.cli import ExportKindOpt
from codeatlas.server.models.export import ExportKind

COMMANDS = ["serve", "import", "index", "refresh", "export", "eval", "bench"]
EXPOSURE_FLAG = "--i-understand-network-exposure"


def test_root_help_lists_commands(cli: CliInvoker) -> None:
    result = cli("--help")
    assert result.exit_code == 0
    for cmd in COMMANDS:
        assert cmd in result.output


def test_version(cli: CliInvoker) -> None:
    result = cli("--version")
    assert result.exit_code == 0
    assert __version__ in result.output


@pytest.mark.parametrize("cmd", COMMANDS)
def test_command_help(cli: CliInvoker, cmd: str) -> None:
    assert cli(cmd, "--help").exit_code == 0


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Commands of the runners that ``eval`` and ``bench`` would start; none is started."""
    commands: list[list[str]] = []

    def run(command: list[str], *, cwd: Path, check: bool) -> SimpleNamespace:
        assert (cwd / "SPEC.md").is_file()
        assert command[0] == sys.executable
        assert command[1] == "-m"
        commands.append(command[2:])
        return SimpleNamespace(returncode=3 if "ai" in command[2] else 0)

    monkeypatch.setattr("codeatlas.cli.subprocess.run", run)
    return commands


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["eval", "static"], ["evals.run_static"]),
        (["eval", "impact"], ["evals.run_impact"]),
        (["eval", "retrieval"], ["evals.run_retrieval"]),
        (["eval", "retrieval", "--split", "test"], ["evals.run_retrieval", "--split", "test"]),
        (
            ["bench", "small", "--runs", "1", "--embed-runs", "0"],
            ["benchmarks.run_indexing", "small", "--runs", "1", "--embed-runs", "0"],
        ),
    ],
)
def test_eval_and_bench_start_the_runners(
    cli: CliInvoker, started: list[list[str]], argv: list[str], expected: list[str]
) -> None:
    result = cli(*argv)
    assert result.exit_code == 0, result.output
    assert started == [expected]
    for module in (command[0] for command in started):
        assert importlib.util.find_spec(module) is not None


def test_eval_reports_failures_and_resolves_the_results_directory(
    cli: CliInvoker, started: list[list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = cli("eval", "ai", "--provider", "groq", "--out", "results")
    assert result.exit_code == 3
    out = str(tmp_path / "results")
    assert started == [["evals.run_ai", "--out", out, "--provider", "groq"]]


def test_eval_rejects_options_of_another_suite(cli: CliInvoker, started: list[list[str]]) -> None:
    assert cli("eval", "static", "--split", "test").exit_code == 2
    assert cli("eval", "retrieval", "--provider", "gemini").exit_code == 2
    assert started == []


def test_eval_outside_a_checkout_says_so(
    cli: CliInvoker,
    started: list[list[str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("codeatlas.cli.__file__", str(tmp_path / "codeatlas" / "cli.py"))
    result = cli("bench", "small")
    assert result.exit_code == 1
    assert "source checkout" in result.output
    assert started == []


def test_serve_refuses_network_exposure_without_flag(cli: CliInvoker) -> None:
    result = cli("serve", "--host", "0.0.0.0")
    assert result.exit_code != 0
    assert EXPOSURE_FLAG in result.output
    assert "not implemented yet" not in result.output


def _capture_uvicorn(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def fake_run(app: Any, *, host: str, port: int, log_level: str) -> None:
        seen.update(app=app, host=host, port=port)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    return seen


def test_serve_prints_token_url_and_binds_loopback(
    cli: CliInvoker, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _capture_uvicorn(monkeypatch)
    result = cli("serve", "--port", "9123", "--no-browser")
    assert result.exit_code == 0, result.output
    assert seen["host"] == "127.0.0.1"
    assert seen["port"] == 9123
    token = seen["app"].state.session_token
    assert len(token) >= 32
    assert f"http://127.0.0.1:9123/?token={token}" in result.output


def test_serve_network_exposure_flag_accepted(
    cli: CliInvoker, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _capture_uvicorn(monkeypatch)
    result = cli("serve", "--host", "0.0.0.0", EXPOSURE_FLAG, "--no-browser")
    assert result.exit_code == 0, result.output
    assert seen["host"] == "0.0.0.0"


def test_import_index_refresh_export(cli: CliInvoker, tmp_path: Path) -> None:
    root = copy_fixture("pyshop", tmp_path)
    result = cli("import", str(root))
    assert result.exit_code == 0, result.output
    match = re.search(r"Registered (\S+) ", result.output)
    assert match
    repo = match.group(1)
    assert f"indexed {repo}:" in result.output
    again = cli("import", str(root))
    assert again.exit_code == 1
    assert f"already imported as {repo}" in again.output
    (root / "shop" / "extra.py").write_text("def extra():\n    return 1\n")
    refreshed = cli("refresh", repo)
    assert refreshed.exit_code == 0
    assert "+1 ~0 -0" in refreshed.output
    assert cli("index", repo).exit_code == 0
    out = tmp_path / "normalized.json"
    exported = cli("export", repo, "--kind", "normalized", "--format", "json", "--out", str(out))
    assert exported.exit_code == 0, exported.output
    payload = json.loads(out.read_text())
    assert payload["kind"] == "normalized"
    assert payload["repo_id"] == repo
    assert any(s["qualified_name"] == "shop.extra.extra" for s in payload["payload"]["symbols"])
    stdout = cli("export", repo, "--kind", "dependencies", "--format", "json")
    assert stdout.exit_code == 0
    assert json.loads(stdout.raw.stdout)["kind"] == "dependencies"
    md = cli("export", repo, "--kind", "overview")
    assert md.exit_code == 0, md.output
    assert md.raw.stdout.startswith("# Repository overview: ")
    assert "## Extracted from the repository" in md.raw.stdout
    bad = cli("export", repo, "--kind", "normalized", "--format", "md")
    assert bad.exit_code == 1
    assert "JSON only" in bad.output


def test_cli_errors_are_clear(cli: CliInvoker, tmp_path: Path) -> None:
    for argv in (["index", "nope-12345678"], ["refresh", "nope-12345678"]):
        result = cli(*argv)
        assert result.exit_code == 1
        assert "no repository with id" in result.output
    assert "does not exist" in cli("import", str(tmp_path / "missing")).output
    codespace = cli("import", "https://x-1.app.github.dev/")
    assert codespace.exit_code == 1
    assert "Codespace" in codespace.output
    branch = cli("import", str(tmp_path), "--branch", "main")
    assert branch.exit_code == 2
    assert "URL imports only" in branch.output


def test_invalid_choice_rejected(cli: CliInvoker) -> None:
    result = cli("bench", "huge")
    assert result.exit_code == 2
    assert "Invalid value" in result.output


def test_export_kinds_match_api() -> None:
    assert {k.value for k in ExportKindOpt} == set(get_args(ExportKind.__value__))


def test_cli_env_overrides_ci_terminal(cli: CliInvoker, monkeypatch: pytest.MonkeyPatch) -> None:
    # What GitHub Actions looks like to Rich: forced colour and a narrow terminal.
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setenv("COLUMNS", "40")
    raw = cli("serve", "--host", "0.0.0.0").raw.output
    assert "\x1b[" not in raw
    assert EXPOSURE_FLAG in raw


def test_normalise_output_rejoins_styled_wrapped_text() -> None:
    # Rich styles "-" and "-i" separately and wraps long messages inside a box.
    raw = (
        "\x1b[31m│\x1b[0m machine; pass \x1b[1;36m-\x1b[0m\x1b[1;36m-i\x1b[0m"
        "\x1b[1;36m-understand-network-exposure\x1b[0m to \x1b[31m│\x1b[0m\n"
        "\x1b[31m│\x1b[0m   confirm \x1b[31m│\x1b[0m\n"
        "\x1b[31m╰────────╯\x1b[0m\n"
    )
    assert normalise_output(raw) == f"machine; pass {EXPOSURE_FLAG} to confirm"


def test_serve_hands_an_already_bound_ephemeral_socket_to_uvicorn(
    cli: CliInvoker, monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket

    seen: list[int] = []

    def serve_bound_socket(_server, *, sockets) -> None:
        (listener,) = sockets
        address, port = listener.getsockname()
        assert address == "127.0.0.1"
        assert port > 0
        assert listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
        seen.append(port)

    monkeypatch.setattr(uvicorn.Server, "run", serve_bound_socket)
    result = cli("serve", "--port", "0", "--no-browser")
    assert result.exit_code == 0, result.output
    assert f"http://127.0.0.1:{seen[0]}/?token=" in result.output

from typing import get_args

import pytest
from conftest import CliInvoker, normalise_output

from codeatlas import __version__
from codeatlas.cli import NOT_IMPLEMENTED_EXIT, ExportKindOpt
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


@pytest.mark.parametrize(
    "argv",
    [
        ["serve"],
        ["import", "https://github.com/pallets/flask", "--branch", "main"],
        ["index", "flask-1a2b3c4d"],
        ["refresh", "flask-1a2b3c4d"],
        ["export", "flask-1a2b3c4d", "--kind", "normalized", "--format", "json"],
        ["eval", "retrieval", "--split", "dev"],
        ["bench", "small", "--runs", "1"],
    ],
)
def test_stubs_report_not_implemented(cli: CliInvoker, argv: list[str]) -> None:
    result = cli(*argv)
    assert result.exit_code == NOT_IMPLEMENTED_EXIT
    assert "not implemented yet" in result.output


def test_serve_refuses_network_exposure_without_flag(cli: CliInvoker) -> None:
    result = cli("serve", "--host", "0.0.0.0")
    assert result.exit_code != 0
    assert EXPOSURE_FLAG in result.output
    assert "not implemented yet" not in result.output


def test_serve_network_exposure_flag_accepted(cli: CliInvoker) -> None:
    result = cli("serve", "--host", "0.0.0.0", EXPOSURE_FLAG)
    assert "not implemented yet" in result.output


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

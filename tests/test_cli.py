from typing import get_args

import pytest
from typer.testing import CliRunner

from codeatlas import __version__
from codeatlas.cli import NOT_IMPLEMENTED_EXIT, ExportKindOpt, app
from codeatlas.server.models.export import ExportKind

runner = CliRunner()
COMMANDS = ["serve", "import", "index", "refresh", "export", "eval", "bench"]


def test_root_help_lists_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in COMMANDS:
        assert cmd in result.output


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


@pytest.mark.parametrize("cmd", COMMANDS)
def test_command_help(cmd: str) -> None:
    assert runner.invoke(app, [cmd, "--help"]).exit_code == 0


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
def test_stubs_report_not_implemented(argv: list[str]) -> None:
    result = runner.invoke(app, argv)
    assert result.exit_code == NOT_IMPLEMENTED_EXIT
    assert "not implemented yet" in result.output


def test_serve_refuses_network_exposure_without_flag() -> None:
    result = runner.invoke(app, ["serve", "--host", "0.0.0.0"])
    assert result.exit_code != 0
    assert "--i-understand-network-exposure" in result.output
    assert "not implemented yet" not in result.output


def test_serve_network_exposure_flag_accepted() -> None:
    result = runner.invoke(app, ["serve", "--host", "0.0.0.0", "--i-understand-network-exposure"])
    assert "not implemented yet" in result.output


def test_invalid_choice_rejected() -> None:
    assert runner.invoke(app, ["bench", "huge"]).exit_code == 2
    assert "Invalid value" in runner.invoke(app, ["bench", "huge"]).output


def test_export_kinds_match_api() -> None:
    assert {k.value for k in ExportKindOpt} == set(get_args(ExportKind.__value__))

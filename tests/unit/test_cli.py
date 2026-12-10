"""Tests for the public CLI contract."""

from typer.testing import CliRunner

from musegraph import __version__
from musegraph.cli import app

runner = CliRunner()


def test_version_reports_installed_version() -> None:
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == f"musegraph {__version__}"


def test_root_help_lists_version_command() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "version" in result.stdout

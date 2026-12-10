"""CLI registration test for harmonic analysis."""

from typer.testing import CliRunner

from musegraph.cli import app

runner = CliRunner()


def test_harmony_help_lists_analyze() -> None:
    result = runner.invoke(app, ["harmony", "--help"])

    assert result.exit_code == 0
    assert "analyze" in result.stdout

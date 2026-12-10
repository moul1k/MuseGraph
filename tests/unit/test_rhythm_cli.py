"""CLI registration test for rhythmic features."""

from typer.testing import CliRunner

from musegraph.cli import app

runner = CliRunner()


def test_rhythm_help_lists_extract() -> None:
    result = runner.invoke(app, ["rhythm", "--help"])

    assert result.exit_code == 0
    assert "extract" in result.stdout

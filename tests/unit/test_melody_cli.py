"""Tests for the melody extraction command."""

import json
from pathlib import Path

from typer.testing import CliRunner

from musegraph.cli import app

runner = CliRunner()


def test_melody_extract_returns_representations(valid_midi_path: Path) -> None:
    result = runner.invoke(app, ["melody", "extract", str(valid_midi_path)])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["absolute_pitches"] == [60, 64, 67]
    assert payload["intervals"] == [4, 3]
    assert payload["relative_pitches"] == [0, 4, 7]

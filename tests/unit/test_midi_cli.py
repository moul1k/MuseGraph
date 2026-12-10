"""Tests for public MIDI CLI behavior."""

import json
from pathlib import Path

from typer.testing import CliRunner

from musegraph.cli import app

runner = CliRunner()


def test_midi_inspect_prints_normalized_json(valid_midi_path: Path) -> None:
    result = runner.invoke(app, ["midi", "inspect", str(valid_midi_path)])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["parse_status"] == "success"
    assert payload["note_count"] == 3


def test_midi_validate_fails_for_corrupt_input(corrupt_midi_path: Path) -> None:
    result = runner.invoke(app, ["midi", "validate", str(corrupt_midi_path.parent)])

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert payload["files_failed"] == 1

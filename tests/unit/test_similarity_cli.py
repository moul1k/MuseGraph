"""CLI registration tests for handcrafted retrieval."""

import json
from pathlib import Path

import mido
from typer.testing import CliRunner

from musegraph.cli import app

runner = CliRunner()


def test_similarity_help_lists_all_dimensions() -> None:
    result = runner.invoke(app, ["similar", "--help"])

    assert result.exit_code == 0
    assert "melody" in result.stdout
    assert "harmony" in result.stdout
    assert "rhythm" in result.stdout


def test_similar_melody_runs_end_to_end(valid_midi_path: Path) -> None:
    candidate_path = valid_midi_path.parent / "transposed.mid"
    midi = mido.MidiFile(valid_midi_path)
    for track in midi.tracks:
        for message in track:
            if message.type in {"note_on", "note_off"}:
                message.note += 5
    midi.save(candidate_path)

    result = runner.invoke(
        app,
        ["similar", "melody", str(valid_midi_path), str(valid_midi_path.parent), "--top-k", "1"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert len(payload["results"]) == 1
    assert payload["results"][0]["source_path"].endswith("transposed.mid")
    assert payload["results"][0]["components"]["interval_edit"] == 1

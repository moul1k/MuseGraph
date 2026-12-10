"""Unit tests for tempo-aware and failure-isolated MIDI parsing."""

from pathlib import Path

import mido
import pytest

from musegraph.midi.models import ParseStatus
from musegraph.midi.parser import parse_midi


def test_parse_midi_extracts_tempo_aware_notes(valid_midi_path: Path) -> None:
    result = parse_midi(valid_midi_path)

    assert result.parse_status == ParseStatus.SUCCESS
    assert result.note_count == 3
    assert result.number_of_tracks == 2
    assert result.instruments == (40,)
    assert result.pitch_min == 60
    assert result.pitch_max == 67
    assert result.notes[0].duration == pytest.approx(0.5)
    assert result.notes[1].duration == pytest.approx(1.0)
    assert result.notes[0].source_track == 1
    assert [round(change.bpm) for change in result.tempo_changes] == [120, 60]
    assert sum(result.pitch_class_histogram) == pytest.approx(1.0)
    assert result.estimated_key is not None
    assert result.estimated_mode in {"major", "minor"}


def test_parse_midi_returns_structured_error(corrupt_midi_path: Path) -> None:
    result = parse_midi(corrupt_midi_path)

    assert result.parse_status == ParseStatus.ERROR
    assert result.error_type is not None
    assert result.error_message
    assert result.notes == ()


def test_parse_midi_warns_about_dangling_and_zero_notes(tmp_path: Path) -> None:
    path = tmp_path / "dangling.midi"
    midi = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    track.append(mido.Message("note_on", note=72, velocity=64, time=0))
    midi.tracks.append(track)
    midi.save(path)

    result = parse_midi(path)

    assert result.parse_status == ParseStatus.SUCCESS
    assert result.note_count == 0
    assert any("without a matching note-off" in warning for warning in result.warnings)
    assert any("no complete note events" in warning for warning in result.warnings)


def test_parse_midi_rejects_asynchronous_type_two_without_raising(tmp_path: Path) -> None:
    path = tmp_path / "asynchronous.mid"
    midi = mido.MidiFile(type=2, ticks_per_beat=480)
    midi.tracks.append(mido.MidiTrack())
    midi.save(path)

    result = parse_midi(path)

    assert result.parse_status == ParseStatus.ERROR
    assert result.error_type == "ValueError"
    assert "type-2" in (result.error_message or "")

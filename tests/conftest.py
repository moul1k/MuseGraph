"""Synthetic, copyright-free MIDI fixtures shared by ingestion tests."""

from pathlib import Path

import mido
import pytest


@pytest.fixture
def valid_midi_path(tmp_path: Path) -> Path:
    """Create a two-track MIDI with a tempo change and three pitched notes."""
    path = tmp_path / "valid.mid"
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    conductor = mido.MidiTrack()
    conductor.append(mido.MetaMessage("set_tempo", tempo=500_000, time=0))
    conductor.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    conductor.append(mido.MetaMessage("set_tempo", tempo=1_000_000, time=480))
    midi.tracks.append(conductor)

    notes = mido.MidiTrack()
    notes.append(mido.Message("program_change", channel=0, program=40, time=0))
    notes.append(mido.Message("note_on", channel=0, note=60, velocity=80, time=0))
    notes.append(mido.Message("note_off", channel=0, note=60, velocity=0, time=480))
    notes.append(mido.Message("note_on", channel=0, note=64, velocity=90, time=0))
    notes.append(mido.Message("note_off", channel=0, note=64, velocity=0, time=480))
    notes.append(mido.Message("note_on", channel=0, note=67, velocity=100, time=0))
    notes.append(mido.Message("note_off", channel=0, note=67, velocity=0, time=480))
    midi.tracks.append(notes)
    midi.save(path)
    return path


@pytest.fixture
def corrupt_midi_path(tmp_path: Path) -> Path:
    """Create an invalid file with a MIDI extension."""
    path = tmp_path / "corrupt.mid"
    path.write_bytes(b"not a midi file")
    return path

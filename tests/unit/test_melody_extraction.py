"""Tests for melody selection, reduction, and invariant representations."""

from collections.abc import Iterable
from itertools import pairwise

import pytest
from pydantic import ValidationError

from musegraph.features.melody import MelodyExtractionConfig, MelodyExtractionError, extract_melody
from musegraph.midi.models import MidiParseResult, NoteEvent, ParseStatus


def _note(pitch: int, onset: float, duration: float, track: int, instrument: int = 0) -> NoteEvent:
    onset_tick = round(onset * 480)
    offset_tick = round((onset + duration) * 480)
    return NoteEvent(
        pitch=pitch,
        onset=onset,
        offset=onset + duration,
        duration=duration,
        onset_tick=onset_tick,
        offset_tick=offset_tick,
        velocity=80,
        instrument=instrument,
        channel=track,
        is_percussion=False,
        source_track=track,
    )


def _parsed(notes: Iterable[NoteEvent], file_id: str = "fixture") -> MidiParseResult:
    materialized = tuple(notes)
    return MidiParseResult(
        file_id=file_id,
        source_path="fixture.mid",
        parse_status=ParseStatus.SUCCESS,
        note_count=len(materialized),
        notes=materialized,
    )


def test_selects_monophonic_high_register_track_over_chord_accompaniment() -> None:
    accompaniment = [
        _note(pitch, onset, 1.0, track=0) for onset in (0.0, 1.0, 2.0) for pitch in (48, 52, 55)
    ]
    lead = [
        _note(pitch, onset, 0.8, track=1, instrument=73)
        for pitch, onset in zip((72, 74, 76), (0.0, 1.0, 2.0), strict=True)
    ]

    melody = extract_melody(_parsed([*accompaniment, *lead]))

    assert melody.source_track == 1
    assert melody.absolute_pitches == (72, 74, 76)
    assert melody.intervals == (2, 2)
    assert melody.relative_pitches == (0, 2, 4)
    assert melody.contour == ("up", "up")
    assert melody.candidates[0].monophony_ratio == pytest.approx(1.0)


def test_highest_pitch_skyline_reduces_polyphonic_track() -> None:
    notes = [
        _note(pitch, onset, 0.9, track=2)
        for onset, pitches in ((0.0, (60, 64, 67)), (1.0, (62, 65, 69)))
        for pitch in pitches
    ]

    melody = extract_melody(_parsed(notes), MelodyExtractionConfig(minimum_notes=1))

    assert melody.absolute_pitches == (67, 69)
    assert all(previous.offset <= current.onset for previous, current in pairwise(melody.notes))


def test_transposition_preserves_relative_representations() -> None:
    original_notes = [
        _note(pitch, index, 0.5, track=1) for index, pitch in enumerate((60, 62, 61, 65))
    ]
    transposed_notes = [
        note.model_copy(update={"pitch": note.pitch + 7}) for note in original_notes
    ]

    original = extract_melody(_parsed(original_notes, "original"))
    transposed = extract_melody(_parsed(transposed_notes, "transposed"))

    assert transposed.absolute_pitches != original.absolute_pitches
    assert transposed.intervals == original.intervals
    assert transposed.relative_pitches == original.relative_pitches
    assert transposed.contour == original.contour
    assert transposed.normalized_durations == original.normalized_durations


def test_rejects_failed_parse_and_insufficient_notes() -> None:
    failed = MidiParseResult(
        file_id="failed",
        source_path="failed.mid",
        parse_status=ParseStatus.ERROR,
        error_type="ValueError",
        error_message="bad",
    )
    with pytest.raises(MelodyExtractionError, match="failed MIDI parse"):
        extract_melody(failed)
    with pytest.raises(MelodyExtractionError, match="at least 3 notes"):
        extract_melody(_parsed([_note(60, 0.0, 1.0, track=0)]))


def test_configuration_requires_a_positive_weight() -> None:
    with pytest.raises(ValidationError, match="At least one melody salience weight"):
        MelodyExtractionConfig(
            monophony_weight=0,
            register_weight=0,
            density_weight=0,
            note_count_weight=0,
            instrument_weight=0,
        )

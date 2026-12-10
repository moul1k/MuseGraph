"""Tests for beat-normalized rhythmic descriptors."""

from collections.abc import Iterable

import pytest

from musegraph.features.rhythm import RhythmExtractionError, extract_rhythm
from musegraph.midi.models import MidiParseResult, NoteEvent, ParseStatus, TimeSignatureEvent


def _midi(
    onset_ticks: Iterable[int],
    *,
    seconds_per_beat: float,
    file_id: str,
    denominator: int = 4,
) -> MidiParseResult:
    notes = tuple(
        NoteEvent(
            pitch=60 + index,
            onset=tick / 480 * seconds_per_beat,
            offset=(tick + 240) / 480 * seconds_per_beat,
            duration=0.5 * seconds_per_beat,
            onset_tick=tick,
            offset_tick=tick + 240,
            velocity=80,
            instrument=0,
            channel=0,
            is_percussion=False,
            source_track=1,
        )
        for index, tick in enumerate(onset_ticks)
    )
    return MidiParseResult(
        file_id=file_id,
        source_path=f"{file_id}.mid",
        parse_status=ParseStatus.SUCCESS,
        ticks_per_beat=480,
        estimated_tempo=60 / seconds_per_beat,
        time_signatures=(
            TimeSignatureEvent(
                time=0, tick=0, numerator=6 if denominator == 8 else 4, denominator=denominator
            ),
        ),
        note_count=len(notes),
        notes=notes,
    )


def test_beat_representations_are_tempo_invariant() -> None:
    fast = extract_rhythm(_midi((0, 240, 480, 960), seconds_per_beat=0.5, file_id="fast"))
    slow = extract_rhythm(_midi((0, 240, 480, 960), seconds_per_beat=1.0, file_id="slow"))

    assert fast.tempo_bpm == 120
    assert slow.tempo_bpm == 60
    assert fast.inter_onset_intervals_beats == slow.inter_onset_intervals_beats
    assert fast.duration_beats == slow.duration_beats
    assert fast.normalized_inter_onset_intervals == slow.normalized_inter_onset_intervals
    assert fast.rhythmic_tokens == slow.rhythmic_tokens


def test_syncopation_proxy_distinguishes_beats_from_eighth_note_offbeats() -> None:
    on_beats = extract_rhythm(_midi((0, 480, 960), seconds_per_beat=0.5, file_id="on"))
    offbeats = extract_rhythm(_midi((240, 720, 1200), seconds_per_beat=0.5, file_id="off"))

    assert on_beats.syncopation_proxy == pytest.approx(0)
    assert offbeats.syncopation_proxy == pytest.approx(1)


def test_six_eight_meter_produces_three_quarter_note_beat_grid() -> None:
    rhythm = extract_rhythm(
        _midi(
            (0, 240, 480, 720, 960, 1200), seconds_per_beat=0.5, file_id="six-eight", denominator=8
        )
    )

    assert rhythm.numerator == 6
    assert rhythm.denominator == 8
    assert len(rhythm.onset_pattern) == 12


def test_rejects_empty_pitched_material() -> None:
    empty = MidiParseResult(
        file_id="empty",
        source_path="empty.mid",
        parse_status=ParseStatus.SUCCESS,
        ticks_per_beat=480,
    )

    with pytest.raises(RhythmExtractionError, match="No positive-duration pitched notes"):
        extract_rhythm(empty)

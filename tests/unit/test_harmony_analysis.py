"""Tests for chord estimation and functional transposition invariance."""

from collections.abc import Iterable

import pytest

from musegraph.features.harmony import HarmonyAnalysisError, analyze_harmony
from musegraph.midi.models import MidiParseResult, NoteEvent, ParseStatus

QUALITY_INTERVALS = {"major": (0, 4, 7), "minor": (0, 3, 7)}


def _progression(
    roots_and_qualities: Iterable[tuple[int, str]],
    *,
    file_id: str,
) -> MidiParseResult:
    notes: list[NoteEvent] = []
    for chord_index, (root, quality) in enumerate(roots_and_qualities):
        for interval in QUALITY_INTERVALS[quality]:
            notes.append(
                NoteEvent(
                    pitch=48 + root + interval,
                    onset=chord_index * 0.5,
                    offset=(chord_index + 1) * 0.5,
                    duration=0.5,
                    onset_tick=chord_index * 480,
                    offset_tick=(chord_index + 1) * 480,
                    velocity=80,
                    instrument=0,
                    channel=0,
                    is_percussion=False,
                    source_track=1,
                )
            )
    return MidiParseResult(
        file_id=file_id,
        source_path=f"{file_id}.mid",
        parse_status=ParseStatus.SUCCESS,
        ticks_per_beat=480,
        estimated_key="C",
        estimated_mode="major",
        note_count=len(notes),
        notes=tuple(notes),
    )


def test_functional_progression_is_transposition_invariant() -> None:
    c_progression = _progression(
        ((0, "major"), (7, "major"), (9, "minor"), (5, "major")), file_id="c"
    )
    d_progression = _progression(
        ((2, "major"), (9, "major"), (11, "minor"), (7, "major")), file_id="d"
    )

    c_analysis = analyze_harmony(c_progression, tonic_pitch_class=0, mode="major")
    d_analysis = analyze_harmony(d_progression, tonic_pitch_class=2, mode="major")

    assert c_analysis.chord_labels == ("C:maj", "G:maj", "A:min", "F:maj")
    assert d_analysis.chord_labels == ("D:maj", "A:maj", "B:min", "G:maj")
    assert c_analysis.roman_numerals == ("I", "V", "vi", "IV")
    assert d_analysis.roman_numerals == c_analysis.roman_numerals
    assert d_analysis.chord_bigrams == c_analysis.chord_bigrams
    assert d_analysis.harmonic_rhythm == c_analysis.harmonic_rhythm


def test_detects_dominant_tonic_cadence() -> None:
    midi = _progression(((0, "major"), (7, "major"), (0, "major")), file_id="cadence")

    analysis = analyze_harmony(midi, tonic_pitch_class=0)

    assert analysis.cadence_candidates == (2,)
    assert any(
        transition.source == "V" and transition.target == "I" for transition in analysis.transitions
    )


def test_rejects_missing_pitched_evidence() -> None:
    empty = MidiParseResult(
        file_id="empty",
        source_path="empty.mid",
        parse_status=ParseStatus.SUCCESS,
        ticks_per_beat=480,
    )

    with pytest.raises(HarmonyAnalysisError, match="No pitched notes"):
        analyze_harmony(empty, tonic_pitch_class=0)

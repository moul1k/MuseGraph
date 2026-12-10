"""Deterministic tests for handcrafted exact retrieval baselines."""

from collections.abc import Iterable

import pytest
from pydantic import ValidationError

from musegraph.features.harmony import analyze_harmony
from musegraph.features.melody import extract_melody
from musegraph.features.rhythm import extract_rhythm
from musegraph.midi.models import MidiParseResult, NoteEvent, ParseStatus
from musegraph.retrieval import (
    HarmonyNGramSimilarity,
    MelodyNGramSimilarity,
    MelodySimilarityConfig,
    RhythmFeatureSimilarity,
)


def _sequence(pitches: Iterable[int], onset_ticks: Iterable[int], file_id: str) -> MidiParseResult:
    notes = tuple(
        NoteEvent(
            pitch=pitch,
            onset=tick / 960,
            offset=(tick + 240) / 960,
            duration=0.25,
            onset_tick=tick,
            offset_tick=tick + 240,
            velocity=80,
            instrument=73,
            channel=0,
            is_percussion=False,
            source_track=1,
        )
        for pitch, tick in zip(pitches, onset_ticks, strict=True)
    )
    return MidiParseResult(
        file_id=file_id,
        source_path=f"{file_id}.mid",
        parse_status=ParseStatus.SUCCESS,
        ticks_per_beat=480,
        estimated_tempo=120,
        estimated_key="C",
        estimated_mode="major",
        note_count=len(notes),
        notes=notes,
    )


def _harmony(roots: Iterable[tuple[int, str]], file_id: str) -> MidiParseResult:
    intervals = {"major": (0, 4, 7), "minor": (0, 3, 7)}
    notes: list[NoteEvent] = []
    for index, (root, quality) in enumerate(roots):
        for interval in intervals[quality]:
            notes.append(
                NoteEvent(
                    pitch=48 + root + interval,
                    onset=index * 0.5,
                    offset=(index + 1) * 0.5,
                    duration=0.5,
                    onset_tick=index * 480,
                    offset_tick=(index + 1) * 480,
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
        estimated_tempo=120,
        note_count=len(notes),
        notes=tuple(notes),
    )


def test_melody_model_prefers_transposed_interval_match() -> None:
    query = extract_melody(_sequence((60, 62, 64, 67, 65), (0, 480, 960, 1440, 1920), "query"))
    transposed = extract_melody(
        _sequence((67, 69, 71, 74, 72), (0, 480, 960, 1440, 1920), "transposed")
    )
    different = extract_melody(
        _sequence((60, 55, 59, 52, 58), (0, 480, 960, 1440, 1920), "different")
    )

    results = (
        MelodyNGramSimilarity().fit({"transposed": transposed, "different": different}).query(query)
    )

    assert results[0].item_id == "transposed"
    assert results[0].components["interval_edit"] == 1


def test_harmony_model_prefers_transposed_functional_progression() -> None:
    query = analyze_harmony(
        _harmony(((0, "major"), (7, "major"), (9, "minor"), (5, "major")), "query"),
        tonic_pitch_class=0,
    )
    transposed = analyze_harmony(
        _harmony(((2, "major"), (9, "major"), (11, "minor"), (7, "major")), "transposed"),
        tonic_pitch_class=2,
    )
    different = analyze_harmony(
        _harmony(((0, "major"), (5, "major"), (7, "major"), (0, "major")), "different"),
        tonic_pitch_class=0,
    )

    results = (
        HarmonyNGramSimilarity()
        .fit({"transposed": transposed, "different": different})
        .query(query)
    )

    assert results[0].item_id == "transposed"
    assert results[0].score == pytest.approx(1)


def test_rhythm_model_prefers_tempo_invariant_pattern_match() -> None:
    query = extract_rhythm(_sequence((60, 62, 64, 65), (0, 240, 480, 960), "query"))
    same_pattern = extract_rhythm(_sequence((70, 72, 74, 75), (0, 240, 480, 960), "same-pattern"))
    offbeat_pattern = extract_rhythm(_sequence((60, 62, 64, 65), (120, 360, 600, 1080), "offbeat"))

    results = (
        RhythmFeatureSimilarity()
        .fit({"same-pattern": same_pattern, "offbeat": offbeat_pattern})
        .query(query)
    )

    assert results[0].item_id == "same-pattern"
    assert results[0].score == pytest.approx(1)


def test_similarity_model_validates_corpus_and_top_k() -> None:
    model = MelodyNGramSimilarity()
    with pytest.raises(ValueError, match="cannot be empty"):
        model.fit({})

    melody = extract_melody(_sequence((60, 62, 64), (0, 480, 960), "one"))
    with pytest.raises(ValueError, match="top_k must be positive"):
        model.fit({"one": melody}).query(melody, top_k=0)

    with pytest.raises(ValidationError, match="At least one similarity weight"):
        MelodySimilarityConfig(
            interval_tfidf_weight=0,
            contour_edit_weight=0,
            interval_edit_weight=0,
            interval_dtw_weight=0,
            pitch_class_cosine_weight=0,
        )

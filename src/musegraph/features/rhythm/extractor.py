"""Normalized rhythmic features from symbolic note timing."""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise
from statistics import median

from musegraph.features.rhythm.models import DistributionSummary, RhythmConfig, RhythmFeatures
from musegraph.midi.models import MidiParseResult, NoteEvent, ParseStatus


class RhythmExtractionError(ValueError):
    """Raised when a MIDI record has insufficient timing evidence."""


def _normalize(values: tuple[float, ...]) -> tuple[float, ...]:
    positive = [value for value in values if value > 0]
    scale = median(positive) if positive else 1.0
    return tuple(value / scale for value in values)


def _distribution(values: Sequence[float]) -> DistributionSummary:
    if not values:
        return DistributionSummary(minimum=0, maximum=0, mean=0, standard_deviation=0, median=0)
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return DistributionSummary(
        minimum=min(values),
        maximum=max(values),
        mean=mean,
        standard_deviation=math.sqrt(variance),
        median=median(values),
    )


def _select_onsets(notes: list[NoteEvent], deduplicate: bool) -> list[NoteEvent]:
    ordered = sorted(notes, key=lambda note: (note.onset_tick, -note.pitch, note.offset_tick))
    if not deduplicate:
        return ordered
    selected: list[NoteEvent] = []
    seen: set[int] = set()
    for note in ordered:
        if note.onset_tick not in seen:
            selected.append(note)
            seen.add(note.onset_tick)
    return selected


def extract_rhythm(
    midi: MidiParseResult,
    *,
    notes: Sequence[NoteEvent] | None = None,
    config: RhythmConfig | None = None,
) -> RhythmFeatures:
    """Extract beat-normalized descriptors from pitched note events."""
    if midi.parse_status != ParseStatus.SUCCESS:
        raise RhythmExtractionError("Cannot extract rhythm from a failed MIDI parse")
    if not midi.ticks_per_beat:
        raise RhythmExtractionError("ticks_per_beat is required for rhythmic analysis")
    resolved_config = config or RhythmConfig()
    source_notes = (
        list(notes)
        if notes is not None
        else [note for note in midi.notes if not note.is_percussion]
    )
    source_notes = [note for note in source_notes if note.duration > 0]
    if not source_notes:
        raise RhythmExtractionError("No positive-duration pitched notes are available")
    onsets = _select_onsets(source_notes, resolved_config.deduplicate_simultaneous_onsets)
    ticks_per_beat = midi.ticks_per_beat
    onset_beats = tuple(note.onset_tick / ticks_per_beat for note in onsets)
    onset_intervals = tuple(current - previous for previous, current in pairwise(onset_beats))
    durations = tuple((note.offset_tick - note.onset_tick) / ticks_per_beat for note in onsets)
    signature = midi.time_signatures[0] if midi.time_signatures else None
    numerator = signature.numerator if signature else 4
    denominator = signature.denominator if signature else 4
    measure_beats = numerator * 4 / denominator
    beat_positions = tuple(onset % measure_beats for onset in onset_beats)
    relative_positions = tuple(position % 1.0 for position in onset_beats)
    grid_size = max(1, round(measure_beats * resolved_config.subdivisions_per_beat))
    pattern = [0] * grid_size
    for position in beat_positions:
        grid_index = round(position * resolved_config.subdivisions_per_beat) % grid_size
        pattern[grid_index] = 1
    quantized_iois = tuple(
        round(value * resolved_config.subdivisions_per_beat) for value in onset_intervals
    )
    quantized_durations = tuple(
        round(value * resolved_config.subdivisions_per_beat) for value in durations
    )
    tokens = tuple(
        f"i{quantized_iois[index - 1] if index else 0}:d{duration}"
        for index, duration in enumerate(quantized_durations)
    )
    size = resolved_config.ngram_size
    ngrams = tuple(
        "|".join(tokens[index : index + size]) for index in range(len(tokens) - size + 1)
    )
    syncopation = sum(min(position, 1.0 - position) * 2 for position in relative_positions) / len(
        relative_positions
    )
    span_beats = max(
        max(note.offset_tick for note in source_notes) / ticks_per_beat - min(onset_beats),
        1e-9,
    )
    return RhythmFeatures(
        file_id=midi.file_id,
        tempo_bpm=midi.estimated_tempo or 120.0,
        numerator=numerator,
        denominator=denominator,
        note_density_per_beat=len(onsets) / span_beats,
        onset_count=len(onsets),
        onset_beats=onset_beats,
        beat_relative_positions=relative_positions,
        inter_onset_intervals_beats=onset_intervals,
        duration_beats=durations,
        normalized_inter_onset_intervals=_normalize(onset_intervals),
        normalized_durations=_normalize(durations),
        onset_pattern=tuple(pattern),
        rhythmic_tokens=tokens,
        rhythmic_ngrams=ngrams,
        syncopation_proxy=syncopation,
        inter_onset_distribution=_distribution(onset_intervals),
        duration_distribution=_distribution(durations),
    )

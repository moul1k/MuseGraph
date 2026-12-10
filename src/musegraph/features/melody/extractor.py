"""Interpretable primary-melody extraction baseline."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from itertools import pairwise
from statistics import median

from musegraph.features.melody.models import (
    ContourDirection,
    MelodyCandidateScore,
    MelodyExtractionConfig,
    MelodyRepresentation,
)
from musegraph.midi.models import MidiParseResult, NoteEvent, ParseStatus


class MelodyExtractionError(ValueError):
    """Raised when a parsed MIDI record has no viable melody candidate."""


def _union_duration(notes: Sequence[NoteEvent]) -> float:
    intervals = sorted((note.onset, note.offset) for note in notes if note.offset > note.onset)
    if not intervals:
        return 0.0
    total = 0.0
    start, end = intervals[0]
    for next_start, next_end in intervals[1:]:
        if next_start > end:
            total += end - start
            start, end = next_start, next_end
        else:
            end = max(end, next_end)
    return total + end - start


def _monophony_ratio(notes: Sequence[NoteEvent]) -> float:
    summed_duration = sum(note.duration for note in notes)
    return min(1.0, _union_duration(notes) / summed_duration) if summed_duration > 0 else 0.0


def _instrument_prior(programs: set[int]) -> float:
    """Score General MIDI programs by a documented, intentionally broad melody prior."""
    if not programs:
        return 0.5

    def score(program: int) -> float:
        if 80 <= program <= 87:  # Synth leads
            return 1.0
        if 64 <= program <= 79:  # Reeds, pipes, and solo winds
            return 0.9
        if 40 <= program <= 55:  # Strings, ensemble, and voice
            return 0.8
        if 0 <= program <= 31 or 56 <= program <= 63:
            return 0.65  # Keys, guitars, brass
        if 32 <= program <= 39:
            return 0.2  # Bass family
        return 0.5

    return max(score(program) for program in programs)


def _score_candidate(
    source_track: int,
    notes: Sequence[NoteEvent],
    config: MelodyExtractionConfig,
) -> MelodyCandidateScore:
    first_onset = min(note.onset for note in notes)
    last_offset = max(note.offset for note in notes)
    span = max(last_offset - first_onset, 1e-9)
    note_density = len(notes) / span
    mean_pitch = sum(note.pitch for note in notes) / len(notes)
    monophony = _monophony_ratio(notes)
    register = min(1.0, max(0.0, (mean_pitch - 36.0) / 60.0))
    density = math.exp(-abs(math.log(note_density / config.target_note_density)))
    count = 1.0 - math.exp(-len(notes) / 8.0)
    instrument = _instrument_prior({note.instrument for note in notes})
    salience = (
        config.monophony_weight * monophony
        + config.register_weight * register
        + config.density_weight * density
        + config.note_count_weight * count
        + config.instrument_weight * instrument
    ) / config.weight_sum
    return MelodyCandidateScore(
        source_track=source_track,
        note_count=len(notes),
        mean_pitch=mean_pitch,
        note_density=note_density,
        monophony_ratio=monophony,
        register_score=register,
        density_score=density,
        note_count_score=count,
        instrument_score=instrument,
        salience_score=salience,
    )


def _highest_pitch_skyline(notes: Sequence[NoteEvent]) -> tuple[NoteEvent, ...]:
    """Create a deterministic monophonic line, preferring higher overlapping notes."""
    ordered = sorted(notes, key=lambda note: (note.onset_tick, -note.pitch, note.offset_tick))
    skyline: list[NoteEvent] = []
    for note in ordered:
        if note.duration <= 0:
            continue
        if skyline and note.onset_tick < skyline[-1].offset_tick:
            previous = skyline[-1]
            if note.pitch <= previous.pitch:
                continue
            if note.onset_tick == previous.onset_tick:
                skyline.pop()
            else:
                truncated_duration = max(0.0, note.onset - previous.onset)
                skyline[-1] = previous.model_copy(
                    update={
                        "offset": note.onset,
                        "duration": truncated_duration,
                        "offset_tick": note.onset_tick,
                    }
                )
        skyline.append(note)
    return tuple(skyline)


def _normalize(values: tuple[float, ...]) -> tuple[float, ...]:
    positive = [value for value in values if value > 0]
    scale = median(positive) if positive else 1.0
    return tuple(value / scale for value in values)


def _represent(
    midi: MidiParseResult,
    selected: MelodyCandidateScore,
    candidates: tuple[MelodyCandidateScore, ...],
    notes: tuple[NoteEvent, ...],
) -> MelodyRepresentation:
    pitches = tuple(note.pitch for note in notes)
    intervals = tuple(current - previous for previous, current in pairwise(pitches))
    contour = tuple(
        ContourDirection.UP
        if interval > 0
        else ContourDirection.DOWN
        if interval < 0
        else ContourDirection.REPEAT
        for interval in intervals
    )
    durations = tuple(note.duration for note in notes)
    onset_intervals = tuple(current.onset - previous.onset for previous, current in pairwise(notes))
    return MelodyRepresentation(
        file_id=midi.file_id,
        source_track=selected.source_track,
        salience_score=selected.salience_score,
        candidates=candidates,
        notes=notes,
        absolute_pitches=pitches,
        intervals=intervals,
        pitch_classes=tuple(pitch % 12 for pitch in pitches),
        relative_pitches=tuple(pitch - pitches[0] for pitch in pitches),
        contour=contour,
        durations=durations,
        inter_onset_intervals=onset_intervals,
        normalized_durations=_normalize(durations),
        normalized_inter_onset_intervals=_normalize(onset_intervals),
    )


def extract_melody(
    midi: MidiParseResult,
    config: MelodyExtractionConfig | None = None,
) -> MelodyRepresentation:
    """Select and reduce the most salient pitched track in a parsed MIDI record."""
    if midi.parse_status != ParseStatus.SUCCESS:
        raise MelodyExtractionError("Cannot extract melody from a failed MIDI parse")
    resolved_config = config or MelodyExtractionConfig()
    tracks: defaultdict[int, list[NoteEvent]] = defaultdict(list)
    for note in midi.notes:
        if not note.is_percussion:
            tracks[note.source_track].append(note)
    eligible = {
        source_track: notes
        for source_track, notes in tracks.items()
        if len(notes) >= resolved_config.minimum_notes
    }
    if not eligible:
        raise MelodyExtractionError(
            f"No non-percussion track contains at least {resolved_config.minimum_notes} notes"
        )
    candidates = tuple(
        sorted(
            (
                _score_candidate(source_track, notes, resolved_config)
                for source_track, notes in eligible.items()
            ),
            key=lambda candidate: (-candidate.salience_score, candidate.source_track),
        )
    )
    selected = candidates[0]
    skyline = _highest_pitch_skyline(eligible[selected.source_track])
    if not skyline:
        raise MelodyExtractionError("Selected melody track produced no positive-duration notes")
    return _represent(midi, selected, candidates, skyline)

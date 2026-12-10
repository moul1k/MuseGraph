"""Beat-domain passage features and transposition-invariant local alignment."""

from bisect import bisect_left
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import islice, pairwise
from math import exp, log
from statistics import median

from pydantic import BaseModel, ConfigDict, Field, model_validator

from musegraph.catalog.repository import TrackSummary
from musegraph.features.harmony.models import HarmonyAnalysis
from musegraph.features.melody.models import MelodyRepresentation

MIN_NOTES = 4
MAX_NOTES = 32
WINDOW_LENGTHS = (4, 8, 16, 32)


class BeatRange(BaseModel):
    """Half-open range in quarter-note beats from the start of the MIDI."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    start: float = Field(ge=0)
    end: float = Field(gt=0)

    @model_validator(mode="after")
    def check_order(self) -> "BeatRange":
        if self.end <= self.start:
            raise ValueError("Passage end must follow its start")
        return self


class PassageEvidence(BaseModel):
    """An alignment anchored to the actual spans and notes used for scoring."""

    query: BeatRange
    match: BeatRange
    query_pitches: tuple[int, ...]
    match_pitches: tuple[int, ...]
    matched_intervals: int
    query_intervals: int
    transposition_semitones: int | None
    query_chords: tuple[str, ...]
    match_chords: tuple[str, ...]


class PassageHit(BaseModel):
    """Best supporting passage for a catalog track."""

    track: TrackSummary
    score: float
    melody: float
    harmony: float | None
    rhythm: float
    evidence: PassageEvidence


@dataclass(frozen=True, slots=True)
class PassageTrack:
    """Compact reusable melodic line and estimated chord regions."""

    pitches: tuple[int, ...]
    onsets: tuple[float, ...]
    offsets: tuple[float, ...]
    chords: tuple[tuple[float, float, str], ...]

    @classmethod
    def from_features(
        cls, melody: MelodyRepresentation, harmony: HarmonyAnalysis, ticks_per_beat: int
    ) -> "PassageTrack":
        return cls(
            pitches=melody.absolute_pitches,
            onsets=tuple(note.onset_tick / ticks_per_beat for note in melody.notes),
            offsets=tuple(note.offset_tick / ticks_per_beat for note in melody.notes),
            chords=tuple(
                (
                    chord.start_tick / ticks_per_beat,
                    chord.end_tick / ticks_per_beat,
                    chord.roman_numeral,
                )
                for chord in harmony.chords
            ),
        )

    def span(self, start: int, end: int) -> BeatRange:
        return BeatRange(start=self.onsets[start], end=self.offsets[end - 1])

    def chord_labels(self, span: BeatRange) -> tuple[str, ...]:
        index = bisect_left(self.chords, span.start, key=lambda chord: chord[0])
        result: list[str] = []
        for start, end, label in islice(self.chords, max(0, index - 1), None):
            if start >= span.end:
                break
            if end > span.start and label != "N":
                result.append(label)
        return tuple(result)

    def windows(self) -> Iterator[tuple[int, int]]:
        for size in sorted({min(size, len(self.pitches)) for size in WINDOW_LENGTHS}):
            if size < MIN_NOTES:
                continue
            last = len(self.pitches) - size
            stride = max(1, size // 4)
            for start in range(0, last + 1, stride):
                yield start, start + size
            if last % stride:
                yield last, len(self.pitches)


def intervals(pitches: Sequence[int]) -> tuple[int, ...]:
    """Return signed semitone intervals."""
    return tuple(right - left for left, right in pairwise(pitches))


def _ngrams(values: Sequence[int | str]) -> list[str]:
    return sorted(
        {",".join(map(str, values[index : index + 2])) for index in range(len(values) - 1)}
    ) or list(map(str, values))


def passage_tokens(
    track: PassageTrack, start: int, end: int
) -> tuple[list[str], list[str], list[str]]:
    """Build sparse interval, chord and quarter-beat onset tokens for shortlisting."""
    span = track.span(start, end)
    return (
        _ngrams(intervals(track.pitches[start:end])),
        _ngrams(track.chord_labels(span)),
        _ngrams(tuple(round((b - a) * 4) for a, b in pairwise(track.onsets[start:end]))),
    )


def _alignment(
    query: tuple[int, ...], target: tuple[int, ...]
) -> tuple[float, list[tuple[int, int]], int, int]:
    """Smith-Waterman on intervals with a full-query coverage penalty."""
    width = len(target) + 1
    scores = [[0] * width for _ in range(len(query) + 1)]
    trace = [[0] * width for _ in range(len(query) + 1)]
    best, row, col = 0, 0, 0
    for i, left in enumerate(query, start=1):
        for j, right in enumerate(target, start=1):
            choices = (
                0,
                scores[i - 1][j - 1] + (3 if left == right else -2),
                scores[i - 1][j] - 2,
                scores[i][j - 1] - 2,
            )
            step = max(range(4), key=choices.__getitem__)
            scores[i][j], trace[i][j] = choices[step], step
            if scores[i][j] > best:
                best, row, col = scores[i][j], i, j
    end = col + 1
    pairs: list[tuple[int, int]] = []
    while trace[row][col]:
        step = trace[row][col]
        if step == 1 and query[row - 1] == target[col - 1]:
            pairs.append((row - 1, col - 1))
        row -= step in (1, 2)
        col -= step in (1, 3)
    if not pairs:
        return 0.0, [], 0, len(target) + 1
    return best / (3 * len(query)), pairs[::-1], col, end


def compare_passages(
    query: PassageTrack,
    target: PassageTrack,
    query_slice: tuple[int, int],
    target_slice: tuple[int, int],
    *,
    localize_by_melody: bool = True,
) -> tuple[float, float | None, float, PassageEvidence]:
    """Score material and return the candidate span supporting those scores."""
    qs, qe = query_slice
    ts, te = target_slice
    query_pitches = query.pitches[qs:qe]
    candidate = target.pitches[ts:te]
    melodic, pairs, first, end = _alignment(intervals(query_pitches), intervals(candidate))
    if not localize_by_melody:
        first, end = 0, len(candidate)
    query_span = query.span(qs, qe)
    match_span = target.span(ts + first, ts + end)
    q_chords = query.chord_labels(query_span)
    t_chords = target.chord_labels(match_span)
    harmony = (
        SequenceMatcher(None, q_chords, t_chords, autojunk=False).ratio()
        if q_chords and t_chords
        else None
    )
    # Rhythm comparison uses the chosen span, independent of pitch agreement.
    q_ioi = tuple(b - a for a, b in pairwise(query.onsets[qs:qe]))
    t_ioi = tuple(b - a for a, b in pairwise(target.onsets[ts + first : ts + end]))
    rhythm = sum(
        exp(-abs(log(a / b))) for a, b in zip(q_ioi, t_ioi, strict=False) if a > 0 and b > 0
    ) / max(len(q_ioi), len(t_ioi))
    shifts = [
        candidate[j + offset] - query_pitches[i + offset] for i, j in pairs for offset in (0, 1)
    ]
    shift = int(median(shifts)) if shifts and min(shifts) == max(shifts) else None
    return (
        melodic,
        harmony,
        rhythm,
        PassageEvidence(
            query=query_span,
            match=match_span,
            query_pitches=query_pitches,
            match_pitches=candidate[first:end],
            matched_intervals=len(pairs),
            query_intervals=len(q_ioi),
            transposition_semitones=shift,
            query_chords=q_chords,
            match_chords=t_chords,
        ),
    )

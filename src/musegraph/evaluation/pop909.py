"""Audit named melody parts and label same-work passage queries from POP909."""

import json
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

import duckdb

from musegraph.data.pop909 import REVISION
from musegraph.evaluation.passage_benchmark import BenchmarkCase, BenchmarkManifest, LabeledMatch
from musegraph.features.melody import MelodyExtractionError, extract_melody
from musegraph.midi.models import NoteEvent, ParseStatus
from musegraph.midi.parser import parse_midi
from musegraph.retrieval.passages import BeatRange, intervals

PHRASE_NOTES = 8


@dataclass(frozen=True, slots=True)
class _NamedMelody:
    track_id: str
    notes: tuple[NoteEvent, ...]
    ticks_per_beat: int
    indexed_onsets: tuple[float, ...]

    def span(self, start: int, end: int) -> BeatRange:
        return BeatRange(
            start=self.notes[start].onset_tick / self.ticks_per_beat,
            end=max(note.offset_tick for note in self.notes[start:end]) / self.ticks_per_beat,
        )

    def phrases(self) -> list[tuple[tuple[int, ...], BeatRange]]:
        pitches = intervals(tuple(note.pitch for note in self.notes))
        return [
            (pitches[index : index + PHRASE_NOTES - 1], self.span(index, index + PHRASE_NOTES))
            for index in range(len(self.notes) - PHRASE_NOTES + 1)
        ]


def _case(
    canonical: _NamedMelody,
    phrases: list[tuple[tuple[int, ...], BeatRange]],
    occurrences: dict[tuple[int, ...], list[LabeledMatch]],
    start: int,
    end: int,
    audit: Counter[str],
    used: set[tuple[int, ...]],
    section: str,
) -> BenchmarkCase | None:
    midpoint = (start + end - 1) / 2
    for index in sorted(range(start, end), key=lambda value: (abs(value - midpoint), value)):
        token, span = phrases[index]
        if len(set(token)) < 3 or token not in occurrences or token in used:
            continue
        note_count = bisect_left(canonical.indexed_onsets, span.end) - bisect_left(
            canonical.indexed_onsets, span.start
        )
        if not 4 <= note_count <= 32:
            audit["unsearchable_query_candidates"] += 1
            continue
        used.add(token)
        return BenchmarkCase(
            track_id=canonical.track_id,
            beats=span,
            matches=tuple(occurrences[token]),
            slice=section,
        )
    return None


def named_melodies(
    catalog: Path, midi_root: Path, *, canonical_only: bool = False
) -> tuple[dict[str, _NamedMelody], Counter[str]]:
    """Read verified publisher melody parts alongside the indexed note onsets."""
    with duckdb.connect(str(catalog), read_only=True) as connection:
        rows = connection.execute(
            """
            SELECT t.track_id, t.source_path, p.features::JSON->'onsets' AS onsets
            FROM tracks t LEFT JOIN passage_tracks p USING(track_id)
            WHERE t.dataset = ? ORDER BY t.track_id
            """,
            [f"pop909:{REVISION[:7]}"],
        ).fetchall()
    audit: Counter[str] = Counter()
    named = {}
    for track_id, source, onsets in rows:
        source_path = midi_root / Path(source).name
        audit["indexed_recordings"] += 1
        canonical = "-v" not in source_path.stem
        if canonical_only and not canonical:
            continue
        suffix = "canonical" if canonical else "alternate"
        parsed = parse_midi(source_path)
        if parsed.parse_status != ParseStatus.SUCCESS or parsed.file_id != track_id:
            raise ValueError(f"Source MIDI changed or is unavailable: {source_path.name}")
        labels = [
            i for i, label in enumerate(parsed.track_names) if label.strip().casefold() == "melody"
        ]
        if len(labels) != 1 or parsed.ticks_per_beat is None:
            audit[f"missing_unique_melody_{suffix}"] += 1
            continue
        audit[f"named_melody_{suffix}"] += 1
        try:
            extracted = extract_melody(parsed)
        except MelodyExtractionError:
            audit[f"extraction_error_{suffix}"] += 1
        else:
            if extracted.source_track == labels[0]:
                audit[f"correct_melody_track_{suffix}"] += 1
        if onsets is None:
            audit["no_search_index"] += 1
            continue
        notes = tuple(
            note
            for note in parsed.notes
            if note.source_track == labels[0]
            and not note.is_percussion
            and note.offset_tick > note.onset_tick
        )
        if len(notes) < PHRASE_NOTES or any(
            left.offset_tick > right.onset_tick for left, right in pairwise(notes)
        ):
            audit[f"too_short_or_overlapping_{suffix}"] += 1
            # Allow overlapping note tails, but reject simultaneous pitches.
            if len(notes) < PHRASE_NOTES or len({note.onset_tick for note in notes}) < len(notes):
                audit[f"excluded_reference_{suffix}"] += 1
                continue
        named[source_path.stem] = _NamedMelody(
            track_id,
            notes,
            parsed.ticks_per_beat,
            tuple(json.loads(onsets)),
        )
    return named, audit


def build_pop909_benchmark(
    catalog: Path, midi_root: Path, *, max_works: int = 100, k: int = 10
) -> tuple[BenchmarkManifest, dict[str, int]]:
    """Use exact interval occurrences on independently named melody tracks as weak labels."""
    named, audit = named_melodies(catalog, midi_root)
    variants: dict[str, list[_NamedMelody]] = defaultdict(list)
    for stem, melody in named.items():
        if "-v" in stem:
            variants[stem.split("-v")[0]].append(melody)
    eligible = sorted(set(named) & variants.keys(), key=lambda work: sha256(work.encode()).digest())
    audit["works_with_usable_canonical_and_alternate"] = len(eligible)
    cases = []
    for work in eligible:
        canonical = named[work]
        occurrences: dict[tuple[int, ...], list[LabeledMatch]] = defaultdict(list)
        for variant in variants[work]:
            if variant.track_id == canonical.track_id:
                continue
            for token, span in variant.phrases():
                occurrences[token].append(LabeledMatch(track_id=variant.track_id, beats=span))
        phrases = canonical.phrases()
        middle = len(phrases) // 2
        used: set[tuple[int, ...]] = set()
        work_cases = [
            case
            for start, end, section in ((0, middle, "early"), (middle, len(phrases), "late"))
            if (case := _case(canonical, phrases, occurrences, start, end, audit, used, section))
        ]
        if work_cases:
            cases.extend(work_cases)
            audit["sampled_works"] += 1
        else:
            audit["works_without_valid_query"] += 1
        if audit["sampled_works"] >= max_works:
            break
    return BenchmarkManifest(
        name=f"pop909-{REVISION[:7]}-same-work-8-notes", cases=tuple(cases), k=k
    ), dict(audit)

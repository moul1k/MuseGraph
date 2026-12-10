"""Beat-window chord templates and functional normalization baseline."""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from itertools import pairwise

from musegraph.features.harmony.models import (
    ChordEvent,
    ChordQuality,
    ChordTransition,
    HarmonyAnalysis,
    HarmonyConfig,
    ModulationCandidate,
)
from musegraph.midi.models import MidiParseResult, NoteEvent, ParseStatus

PITCH_NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
PITCH_NAME_TO_CLASS = {name: index for index, name in enumerate(PITCH_NAMES)} | {
    "Db": 1,
    "D#": 3,
    "Gb": 6,
    "G#": 8,
    "A#": 10,
}
TEMPLATES: dict[ChordQuality, frozenset[int]] = {
    ChordQuality.MAJOR: frozenset({0, 4, 7}),
    ChordQuality.MINOR: frozenset({0, 3, 7}),
    ChordQuality.DIMINISHED: frozenset({0, 3, 6}),
    ChordQuality.AUGMENTED: frozenset({0, 4, 8}),
    ChordQuality.SUSPENDED_SECOND: frozenset({0, 2, 7}),
    ChordQuality.SUSPENDED_FOURTH: frozenset({0, 5, 7}),
    ChordQuality.POWER: frozenset({0, 7}),
}
QUALITY_SUFFIX = {
    ChordQuality.MAJOR: "maj",
    ChordQuality.MINOR: "min",
    ChordQuality.DIMINISHED: "dim",
    ChordQuality.AUGMENTED: "aug",
    ChordQuality.SUSPENDED_SECOND: "sus2",
    ChordQuality.SUSPENDED_FOURTH: "sus4",
    ChordQuality.POWER: "5",
    ChordQuality.UNKNOWN: "?",
}
DEGREES = ("I", "bII", "II", "bIII", "III", "IV", "#IV", "V", "bVI", "VI", "bVII", "VII")


class HarmonyAnalysisError(ValueError):
    """Raised when harmonic analysis lacks viable pitched evidence."""


def _tick_to_seconds(midi: MidiParseResult, tick: int) -> float:
    ticks_per_beat = midi.ticks_per_beat or 480
    index = bisect_right(midi.tempo_changes, tick, key=lambda change: change.tick)
    if index:
        change = midi.tempo_changes[index - 1]
        return (
            change.time
            + (tick - change.tick) * change.microseconds_per_beat / 1_000_000 / ticks_per_beat
        )
    return tick * 0.5 / ticks_per_beat


def _window_weights(notes: list[NoteEvent], start: int, end: int) -> tuple[float, ...]:
    weights = [0.0] * 12
    for note in notes:
        overlap = max(0, min(note.offset_tick, end) - max(note.onset_tick, start))
        if overlap:
            weights[note.pitch % 12] += overlap * max(note.velocity, 1)
    return tuple(weights)


def _match_chord(
    weights: tuple[float, ...], config: HarmonyConfig
) -> tuple[int | None, ChordQuality, float]:
    present = {pitch_class for pitch_class, weight in enumerate(weights) if weight > 0}
    if len(present) < config.minimum_pitch_classes:
        return None, ChordQuality.UNKNOWN, 0.0
    total = sum(weights)
    candidates: list[tuple[float, int, ChordQuality]] = []
    for root in range(12):
        for quality, relative_template in TEMPLATES.items():
            template = {(root + interval) % 12 for interval in relative_template}
            covered_weight = sum(weights[pitch_class] for pitch_class in template) / total
            completeness = len(present & template) / len(template)
            extra = len(present - template) / max(len(present), 1)
            root_bonus = 0.05 if weights[root] > 0 else 0.0
            score = max(
                0.0, min(1.0, 0.6 * covered_weight + 0.4 * completeness - 0.2 * extra + root_bonus)
            )
            candidates.append((score, root, quality))
    score, root, quality = max(candidates, key=lambda candidate: (candidate[0], -candidate[1]))
    if score < config.minimum_chord_score:
        return None, ChordQuality.UNKNOWN, score
    return root, quality, score


def _roman(root: int | None, quality: ChordQuality, tonic: int) -> str:
    if root is None:
        return "N"
    degree = DEGREES[(root - tonic) % 12]
    if quality == ChordQuality.MINOR:
        return degree.lower()
    if quality == ChordQuality.DIMINISHED:
        return f"{degree.lower()}°"
    if quality == ChordQuality.AUGMENTED:
        return f"{degree}+"
    if quality == ChordQuality.SUSPENDED_SECOND:
        return f"{degree}sus2"
    if quality == ChordQuality.SUSPENDED_FOURTH:
        return f"{degree}sus4"
    if quality == ChordQuality.POWER:
        return f"{degree}5"
    return degree


def _resolve_tonic(midi: MidiParseResult, tonic_pitch_class: int | None) -> int:
    if tonic_pitch_class is not None:
        if not 0 <= tonic_pitch_class <= 11:
            raise HarmonyAnalysisError("tonic_pitch_class must be between 0 and 11")
        return tonic_pitch_class
    if midi.estimated_key in PITCH_NAME_TO_CLASS:
        return PITCH_NAME_TO_CLASS[midi.estimated_key]
    raise HarmonyAnalysisError("A tonic is required when MIDI key estimation is unavailable")


def _ngrams(values: tuple[str, ...], size: int) -> tuple[str, ...]:
    return tuple(
        " → ".join(values[index : index + size]) for index in range(len(values) - size + 1)
    )


def analyze_harmony(
    midi: MidiParseResult,
    *,
    tonic_pitch_class: int | None = None,
    mode: str | None = None,
    config: HarmonyConfig | None = None,
) -> HarmonyAnalysis:
    """Estimate a chord sequence and normalize it relative to a tonic."""
    if midi.parse_status != ParseStatus.SUCCESS:
        raise HarmonyAnalysisError("Cannot analyze harmony from a failed MIDI parse")
    if not midi.ticks_per_beat:
        raise HarmonyAnalysisError("ticks_per_beat is required for harmonic analysis")
    notes = [note for note in midi.notes if not note.is_percussion and note.duration > 0]
    if not notes:
        raise HarmonyAnalysisError("No pitched notes are available for harmonic analysis")
    resolved_config = config or HarmonyConfig()
    tonic = _resolve_tonic(midi, tonic_pitch_class)
    resolved_mode = mode or midi.estimated_mode or "unknown"
    window_ticks = max(1, round(midi.ticks_per_beat * resolved_config.window_beats))
    first_tick = min(note.onset_tick for note in notes) // window_ticks * window_ticks
    final_tick = max(note.offset_tick for note in notes)
    windows: list[ChordEvent] = []
    notes.sort(key=lambda note: note.onset_tick)
    active: list[NoteEvent] = []
    next_note = 0
    for start in range(first_tick, final_tick, window_ticks):
        end = min(start + window_ticks, final_tick)
        active = [note for note in active if note.offset_tick > start]
        while next_note < len(notes) and notes[next_note].onset_tick < end:
            if notes[next_note].offset_tick > start:
                active.append(notes[next_note])
            next_note += 1
        weights = _window_weights(active, start, end)
        root, quality, confidence = _match_chord(weights, resolved_config)
        pitch_classes = tuple(index for index, weight in enumerate(weights) if weight > 0)
        label = "N" if root is None else f"{PITCH_NAMES[root]}:{QUALITY_SUFFIX[quality]}"
        roman = _roman(root, quality, tonic)
        event = ChordEvent(
            start_tick=start,
            end_tick=end,
            start_time=_tick_to_seconds(midi, start),
            end_time=_tick_to_seconds(midi, end),
            duration_beats=(end - start) / midi.ticks_per_beat,
            root_pitch_class=root,
            quality=quality,
            label=label,
            roman_numeral=roman,
            pitch_classes=pitch_classes,
            confidence=confidence,
        )
        if windows and (windows[-1].root_pitch_class, windows[-1].quality) == (root, quality):
            previous = windows[-1]
            windows[-1] = previous.model_copy(
                update={
                    "end_tick": event.end_tick,
                    "end_time": event.end_time,
                    "duration_beats": previous.duration_beats + event.duration_beats,
                    "confidence": (previous.confidence + event.confidence) / 2,
                    "pitch_classes": tuple(
                        sorted(set(previous.pitch_classes) | set(pitch_classes))
                    ),
                }
            )
        else:
            windows.append(event)
    chords = tuple(windows)
    labels = tuple(chord.label for chord in chords)
    romans = tuple(chord.roman_numeral for chord in chords)
    transition_counts = Counter(pairwise(romans))
    transitions = tuple(
        ChordTransition(source=source, target=target, count=count)
        for (source, target), count in sorted(transition_counts.items())
    )
    cadences = tuple(
        index
        for index, (previous, current) in enumerate(pairwise(chords), start=1)
        if current.root_pitch_class == tonic
        and previous.root_pitch_class in {(tonic + 5) % 12, (tonic + 7) % 12}
    )
    modulations = tuple(
        ModulationCandidate(
            event_index=index,
            target_pitch_class=current.root_pitch_class,
            evidence="non-global dominant-to-tonic motion",
        )
        for index, (previous, current) in enumerate(pairwise(chords), start=1)
        if current.root_pitch_class is not None
        and current.root_pitch_class != tonic
        and previous.root_pitch_class == (current.root_pitch_class + 7) % 12
    )
    return HarmonyAnalysis(
        file_id=midi.file_id,
        tonic_pitch_class=tonic,
        mode=resolved_mode,
        chords=chords,
        chord_labels=labels,
        roman_numerals=romans,
        chord_bigrams=_ngrams(romans, 2),
        chord_trigrams=_ngrams(romans, 3),
        transitions=transitions,
        harmonic_rhythm=tuple(chord.duration_beats for chord in chords),
        cadence_candidates=cadences,
        modulation_candidates=modulations,
    )

"""Defensive MIDI parsing with tempo-aware note-event normalization."""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import mido

from musegraph.midi.models import (
    MidiParseResult,
    NoteEvent,
    ParseStatus,
    TempoChange,
    TimeSignatureEvent,
)

DEFAULT_TEMPO = 500_000
PERCUSSION_CHANNEL = 9
KEY_NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
MAJOR_PROFILE = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
MINOR_PROFILE = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)


@dataclass(frozen=True, slots=True)
class _OpenNote:
    onset: float
    onset_tick: int
    velocity: int
    instrument: int
    source_track: int


def _file_id(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as midi_file:
        for chunk in iter(lambda: midi_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _correlation(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    left_mean = sum(left) / len(left)
    right_mean = sum(right) / len(right)
    numerator = sum((a - left_mean) * (b - right_mean) for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum((value - left_mean) ** 2 for value in left))
    right_norm = math.sqrt(sum((value - right_mean) ** 2 for value in right))
    return numerator / (left_norm * right_norm) if left_norm and right_norm else 0.0


def _estimate_key(histogram: tuple[float, ...]) -> tuple[str | None, str | None]:
    if not histogram or sum(histogram) == 0:
        return None, None
    candidates: list[tuple[float, int, str]] = []
    for tonic in range(12):
        major = tuple(MAJOR_PROFILE[(pitch_class - tonic) % 12] for pitch_class in range(12))
        minor = tuple(MINOR_PROFILE[(pitch_class - tonic) % 12] for pitch_class in range(12))
        candidates.append((_correlation(histogram, major), tonic, "major"))
        candidates.append((_correlation(histogram, minor), tonic, "minor"))
    _, tonic, mode = max(candidates, key=lambda candidate: candidate[0])
    return KEY_NAMES[tonic], mode


def _ordered_events(
    midi: mido.MidiFile,
) -> list[tuple[int, int, int, mido.Message | mido.MetaMessage]]:
    events: list[tuple[int, int, int, mido.Message | mido.MetaMessage]] = []
    for track_index, track in enumerate(midi.tracks):
        absolute_tick = 0
        for message_index, message in enumerate(track):
            absolute_tick += message.time
            events.append((absolute_tick, track_index, message_index, message))
    return sorted(events, key=lambda event: event[:3])


def _parse_loaded(path: Path, file_id: str, midi: mido.MidiFile) -> MidiParseResult:
    if midi.ticks_per_beat <= 0:
        raise ValueError("MIDI ticks_per_beat must be positive")
    if midi.type == 2:
        raise ValueError("Asynchronous type-2 MIDI files are not supported")

    programs = [0] * 16
    open_notes: defaultdict[tuple[int, int], list[_OpenNote]] = defaultdict(list)
    notes: list[NoteEvent] = []
    tempos: list[TempoChange] = []
    signatures: list[TimeSignatureEvent] = []
    warnings: list[str] = []
    percussion_tracks: set[int] = set()
    absolute_tick = 0
    absolute_time = 0.0
    tempo = DEFAULT_TEMPO

    for event_tick, source_track, _, message in _ordered_events(midi):
        delta_ticks = event_tick - absolute_tick
        absolute_tick = event_tick
        absolute_time += mido.tick2second(delta_ticks, midi.ticks_per_beat, tempo)

        if message.type == "set_tempo":
            tempo = message.tempo
            tempos.append(
                TempoChange(
                    time=absolute_time,
                    tick=absolute_tick,
                    microseconds_per_beat=tempo,
                    bpm=mido.tempo2bpm(tempo),
                )
            )
        elif message.type == "time_signature":
            signatures.append(
                TimeSignatureEvent(
                    time=absolute_time,
                    tick=absolute_tick,
                    numerator=message.numerator,
                    denominator=message.denominator,
                )
            )
        elif message.type == "program_change":
            programs[message.channel] = message.program
        elif message.type == "note_on" and message.velocity > 0:
            if message.channel == PERCUSSION_CHANNEL:
                percussion_tracks.add(source_track)
            open_notes[(message.channel, message.note)].append(
                _OpenNote(
                    onset=absolute_time,
                    onset_tick=absolute_tick,
                    velocity=message.velocity,
                    instrument=programs[message.channel],
                    source_track=source_track,
                )
            )
        elif message.type == "note_off" or (message.type == "note_on" and message.velocity == 0):
            key = (message.channel, message.note)
            if not open_notes[key]:
                warnings.append(
                    f"Unmatched note-off at tick {absolute_tick} for channel {message.channel}, "
                    f"pitch {message.note}"
                )
                continue
            opened = open_notes[key].pop(0)
            notes.append(
                NoteEvent(
                    pitch=message.note,
                    onset=opened.onset,
                    offset=absolute_time,
                    duration=max(0.0, absolute_time - opened.onset),
                    onset_tick=opened.onset_tick,
                    offset_tick=absolute_tick,
                    velocity=opened.velocity,
                    instrument=opened.instrument,
                    channel=message.channel,
                    is_percussion=message.channel == PERCUSSION_CHANNEL,
                    source_track=opened.source_track,
                )
            )

    dangling = sum(len(values) for values in open_notes.values())
    if dangling:
        warnings.append(f"Ignored {dangling} note-on event(s) without a matching note-off")
    if not notes:
        warnings.append("MIDI contains no complete note events")

    notes.sort(key=lambda note: (note.onset_tick, note.pitch, note.channel, note.offset_tick))
    pitch_counts = [0] * 12
    for note in notes:
        if not note.is_percussion:
            pitch_counts[note.pitch % 12] += 1
    pitched_total = sum(pitch_counts)
    histogram = (
        tuple(count / pitched_total for count in pitch_counts) if pitched_total else (0.0,) * 12
    )
    estimated_key, estimated_mode = _estimate_key(histogram)
    velocities = [note.velocity for note in notes]
    velocity_mean = sum(velocities) / len(velocities) if velocities else None
    velocity_variance = (
        sum((velocity - velocity_mean) ** 2 for velocity in velocities) / len(velocities)
        if velocity_mean is not None
        else None
    )
    pitched_notes = [note.pitch for note in notes if not note.is_percussion]
    instruments = tuple(sorted({note.instrument for note in notes if not note.is_percussion}))

    return MidiParseResult(
        file_id=file_id,
        source_path=str(path),
        parse_status=ParseStatus.SUCCESS,
        warnings=tuple(warnings),
        format_type=midi.type,
        ticks_per_beat=midi.ticks_per_beat,
        number_of_tracks=len(midi.tracks),
        track_names=tuple(track.name for track in midi.tracks),
        duration=absolute_time,
        estimated_tempo=tempos[0].bpm if tempos else mido.tempo2bpm(DEFAULT_TEMPO),
        tempo_changes=tuple(tempos),
        time_signatures=tuple(signatures),
        instruments=instruments,
        percussion_tracks=tuple(sorted(percussion_tracks)),
        note_count=len(notes),
        pitch_min=min(pitched_notes) if pitched_notes else None,
        pitch_max=max(pitched_notes) if pitched_notes else None,
        velocity_mean=velocity_mean,
        velocity_std=math.sqrt(velocity_variance) if velocity_variance is not None else None,
        pitch_class_histogram=histogram,
        estimated_key=estimated_key,
        estimated_mode=estimated_mode,
        notes=tuple(notes),
    )


def parse_midi(path: Path) -> MidiParseResult:
    """Parse one MIDI file, returning a structured failure instead of raising."""
    resolved_path = path.resolve()
    try:
        file_id = _file_id(resolved_path)
    except OSError as error:
        return MidiParseResult(
            file_id=hashlib.sha256(str(resolved_path).encode()).hexdigest(),
            source_path=str(resolved_path),
            parse_status=ParseStatus.ERROR,
            error_type=type(error).__name__,
            error_message=str(error),
        )

    try:
        midi = mido.MidiFile(filename=resolved_path, clip=True)
        return _parse_loaded(resolved_path, file_id, midi)
    except Exception as error:  # MIDI decoders can raise several format-specific exceptions.
        return MidiParseResult(
            file_id=file_id,
            source_path=str(resolved_path),
            parse_status=ParseStatus.ERROR,
            error_type=type(error).__name__,
            error_message=str(error),
        )

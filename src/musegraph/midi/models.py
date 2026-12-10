"""Typed records produced by the MIDI ingestion boundary."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ParseStatus(StrEnum):
    """Outcome of parsing one MIDI file."""

    SUCCESS = "success"
    ERROR = "error"


class NoteEvent(BaseModel):
    """One paired MIDI note in absolute seconds and source ticks."""

    model_config = ConfigDict(frozen=True)

    pitch: int = Field(ge=0, le=127)
    onset: float = Field(ge=0)
    offset: float = Field(ge=0)
    duration: float = Field(ge=0)
    onset_tick: int = Field(ge=0)
    offset_tick: int = Field(ge=0)
    velocity: int = Field(ge=0, le=127)
    instrument: int = Field(ge=0, le=127)
    channel: int = Field(ge=0, le=15)
    is_percussion: bool
    source_track: int = Field(ge=0)


class TempoChange(BaseModel):
    """Tempo event resolved to an absolute location."""

    model_config = ConfigDict(frozen=True)

    time: float = Field(ge=0)
    tick: int = Field(ge=0)
    microseconds_per_beat: int = Field(gt=0)
    bpm: float = Field(gt=0)


class TimeSignatureEvent(BaseModel):
    """Time-signature event resolved to an absolute location."""

    model_config = ConfigDict(frozen=True)

    time: float = Field(ge=0)
    tick: int = Field(ge=0)
    numerator: int = Field(gt=0)
    denominator: int = Field(gt=0)


class MidiParseResult(BaseModel):
    """Complete, auditable result for one file, including failures."""

    model_config = ConfigDict(frozen=True)

    file_id: str
    source_path: str
    parse_status: ParseStatus
    error_type: str | None = None
    error_message: str | None = None
    warnings: tuple[str, ...] = ()
    format_type: int | None = None
    ticks_per_beat: int | None = None
    number_of_tracks: int | None = None
    track_names: tuple[str, ...] = ()
    duration: float | None = None
    estimated_tempo: float | None = None
    tempo_changes: tuple[TempoChange, ...] = ()
    time_signatures: tuple[TimeSignatureEvent, ...] = ()
    instruments: tuple[int, ...] = ()
    percussion_tracks: tuple[int, ...] = ()
    note_count: int = 0
    pitch_min: int | None = None
    pitch_max: int | None = None
    velocity_mean: float | None = None
    velocity_std: float | None = None
    pitch_class_histogram: tuple[float, ...] = ()
    estimated_key: str | None = None
    estimated_mode: str | None = None
    notes: tuple[NoteEvent, ...] = ()

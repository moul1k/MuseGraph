"""Validated configuration and outputs for melody extraction."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from musegraph.midi.models import NoteEvent


class ContourDirection(StrEnum):
    """Direction between adjacent melodic pitches."""

    UP = "up"
    DOWN = "down"
    REPEAT = "repeat"


class MelodyExtractionConfig(BaseModel):
    """Weights and thresholds for the interpretable salience baseline."""

    model_config = ConfigDict(frozen=True)

    minimum_notes: int = Field(default=3, ge=1)
    target_note_density: float = Field(default=4.0, gt=0)
    monophony_weight: float = Field(default=0.35, ge=0)
    register_weight: float = Field(default=0.20, ge=0)
    density_weight: float = Field(default=0.15, ge=0)
    note_count_weight: float = Field(default=0.15, ge=0)
    instrument_weight: float = Field(default=0.15, ge=0)

    @model_validator(mode="after")
    def require_positive_weight_sum(self) -> "MelodyExtractionConfig":
        """Reject configurations that cannot rank candidates."""
        if self.weight_sum <= 0:
            raise ValueError("At least one melody salience weight must be positive")
        return self

    @property
    def weight_sum(self) -> float:
        """Return the normalization denominator for the salience score."""
        return (
            self.monophony_weight
            + self.register_weight
            + self.density_weight
            + self.note_count_weight
            + self.instrument_weight
        )


class MelodyCandidateScore(BaseModel):
    """Interpretable factors contributing to one track's salience score."""

    model_config = ConfigDict(frozen=True)

    source_track: int = Field(ge=0)
    note_count: int = Field(ge=0)
    mean_pitch: float = Field(ge=0, le=127)
    note_density: float = Field(ge=0)
    monophony_ratio: float = Field(ge=0, le=1)
    register_score: float = Field(ge=0, le=1)
    density_score: float = Field(ge=0, le=1)
    note_count_score: float = Field(ge=0, le=1)
    instrument_score: float = Field(ge=0, le=1)
    salience_score: float = Field(ge=0, le=1)


class MelodyRepresentation(BaseModel):
    """Selected monophonic line and its similarity-ready representations."""

    model_config = ConfigDict(frozen=True)

    file_id: str
    source_track: int = Field(ge=0)
    selection_method: str = "track_salience_then_highest_pitch_skyline"
    salience_score: float = Field(ge=0, le=1)
    candidates: tuple[MelodyCandidateScore, ...]
    notes: tuple[NoteEvent, ...]
    absolute_pitches: tuple[int, ...]
    intervals: tuple[int, ...]
    pitch_classes: tuple[int, ...]
    relative_pitches: tuple[int, ...]
    contour: tuple[ContourDirection, ...]
    durations: tuple[float, ...]
    inter_onset_intervals: tuple[float, ...]
    normalized_durations: tuple[float, ...]
    normalized_inter_onset_intervals: tuple[float, ...]

"""Typed harmonic-analysis configuration and evidence."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ChordQuality(StrEnum):
    """Chord qualities supported by the template baseline."""

    MAJOR = "major"
    MINOR = "minor"
    DIMINISHED = "diminished"
    AUGMENTED = "augmented"
    SUSPENDED_SECOND = "suspended_second"
    SUSPENDED_FOURTH = "suspended_fourth"
    POWER = "power"
    UNKNOWN = "unknown"


class HarmonyConfig(BaseModel):
    """Validated parameters for beat-window chord estimation."""

    model_config = ConfigDict(frozen=True)

    window_beats: float = Field(default=1.0, gt=0)
    minimum_pitch_classes: int = Field(default=2, ge=1, le=12)
    minimum_chord_score: float = Field(default=0.45, ge=0, le=1)


class ChordEvent(BaseModel):
    """One collapsed chord region with functional evidence."""

    model_config = ConfigDict(frozen=True)

    start_tick: int = Field(ge=0)
    end_tick: int = Field(gt=0)
    start_time: float = Field(ge=0)
    end_time: float = Field(ge=0)
    duration_beats: float = Field(gt=0)
    root_pitch_class: int | None = Field(default=None, ge=0, le=11)
    quality: ChordQuality
    label: str
    roman_numeral: str
    pitch_classes: tuple[int, ...]
    confidence: float = Field(ge=0, le=1)


class ChordTransition(BaseModel):
    """Observed transition count in functional-harmony space."""

    model_config = ConfigDict(frozen=True)

    source: str
    target: str
    count: int = Field(gt=0)


class ModulationCandidate(BaseModel):
    """Heuristic non-global tonicization candidate."""

    model_config = ConfigDict(frozen=True)

    event_index: int = Field(ge=0)
    target_pitch_class: int = Field(ge=0, le=11)
    evidence: str


class HarmonyAnalysis(BaseModel):
    """Similarity-ready harmonic representation for one track."""

    model_config = ConfigDict(frozen=True)

    file_id: str
    tonic_pitch_class: int = Field(ge=0, le=11)
    mode: str
    chords: tuple[ChordEvent, ...]
    chord_labels: tuple[str, ...]
    roman_numerals: tuple[str, ...]
    chord_bigrams: tuple[str, ...]
    chord_trigrams: tuple[str, ...]
    transitions: tuple[ChordTransition, ...]
    harmonic_rhythm: tuple[float, ...]
    cadence_candidates: tuple[int, ...]
    modulation_candidates: tuple[ModulationCandidate, ...]

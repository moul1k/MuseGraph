"""Typed configuration and outputs for rhythmic feature extraction."""

from pydantic import BaseModel, ConfigDict, Field


class RhythmConfig(BaseModel):
    """Quantization parameters for symbolic rhythm descriptors."""

    model_config = ConfigDict(frozen=True)

    subdivisions_per_beat: int = Field(default=4, ge=1, le=24)
    ngram_size: int = Field(default=3, ge=1, le=8)
    deduplicate_simultaneous_onsets: bool = True


class DistributionSummary(BaseModel):
    """Small deterministic summary of one numeric sequence."""

    model_config = ConfigDict(frozen=True)

    minimum: float = Field(ge=0)
    maximum: float = Field(ge=0)
    mean: float = Field(ge=0)
    standard_deviation: float = Field(ge=0)
    median: float = Field(ge=0)


class RhythmFeatures(BaseModel):
    """Similarity-ready rhythmic evidence for one symbolic track."""

    model_config = ConfigDict(frozen=True)

    file_id: str
    tempo_bpm: float = Field(gt=0)
    numerator: int = Field(gt=0)
    denominator: int = Field(gt=0)
    note_density_per_beat: float = Field(ge=0)
    onset_count: int = Field(gt=0)
    onset_beats: tuple[float, ...]
    beat_relative_positions: tuple[float, ...]
    inter_onset_intervals_beats: tuple[float, ...]
    duration_beats: tuple[float, ...]
    normalized_inter_onset_intervals: tuple[float, ...]
    normalized_durations: tuple[float, ...]
    onset_pattern: tuple[int, ...]
    rhythmic_tokens: tuple[str, ...]
    rhythmic_ngrams: tuple[str, ...]
    syncopation_proxy: float = Field(ge=0, le=1)
    inter_onset_distribution: DistributionSummary
    duration_distribution: DistributionSummary

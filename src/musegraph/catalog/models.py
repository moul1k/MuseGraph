"""Canonical catalog records and fixed-width web retrieval features."""

from pydantic import BaseModel, ConfigDict, Field

MELODY_VECTOR_SIZE = 256
HARMONY_VECTOR_SIZE = 128
RHYTHM_VECTOR_SIZE = 128


class CatalogTrack(BaseModel):
    """Track identity and precomputed dimension-specific vectors."""

    model_config = ConfigDict(frozen=True)

    track_id: str
    title: str
    artist: str
    source_path: str
    dataset: str
    duration: float = Field(ge=0)
    note_count: int = Field(ge=0)
    tempo: float = Field(gt=0)
    key: str | None = None
    mode: str | None = None
    melody_vector: tuple[float, ...] = Field(
        min_length=MELODY_VECTOR_SIZE, max_length=MELODY_VECTOR_SIZE
    )
    harmony_vector: tuple[float, ...] = Field(
        min_length=HARMONY_VECTOR_SIZE, max_length=HARMONY_VECTOR_SIZE
    )
    rhythm_vector: tuple[float, ...] = Field(
        min_length=RHYTHM_VECTOR_SIZE, max_length=RHYTHM_VECTOR_SIZE
    )


class CatalogBuildSummary(BaseModel):
    """Auditable outcome of one catalog build."""

    model_config = ConfigDict(frozen=True)

    input_directory: str
    output_path: str
    dataset: str
    discovered: int = Field(ge=0)
    indexed: int = Field(ge=0)
    failed: int = Field(ge=0)
    duplicates: int = Field(default=0, ge=0)
    passage_windows: int = Field(default=0, ge=0)

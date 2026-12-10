"""Validated HTTP request and response contracts."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from musegraph.catalog.repository import Recommendation, TrackSummary


class SimilarityWeights(BaseModel):
    """User controls that directly determine the final ranking score."""

    model_config = ConfigDict(frozen=True)

    melody: float = Field(default=0.7, ge=0, le=1)
    harmony: float = Field(default=0.2, ge=0, le=1)
    rhythm: float = Field(default=0.1, ge=0, le=1)

    @model_validator(mode="after")
    def normalize(self) -> "SimilarityWeights":
        if self.total <= 0:
            raise ValueError("At least one similarity weight must be positive")
        return self

    @property
    def total(self) -> float:
        return self.melody + self.harmony + self.rhythm


class RecommendationRequest(BaseModel):
    """One-to-five seed tracks and explicit ranking controls."""

    model_config = ConfigDict(frozen=True)

    seed_track_ids: list[str] = Field(min_length=1, max_length=5)
    weights: SimilarityWeights = SimilarityWeights()
    top_k: int = Field(default=10, ge=1, le=50)

    @model_validator(mode="after")
    def reject_duplicate_seeds(self) -> "RecommendationRequest":
        if len(set(self.seed_track_ids)) != len(self.seed_track_ids):
            raise ValueError("seed_track_ids must be unique")
        return self


class CatalogStatus(BaseModel):
    """Health response with the active indexed catalog size."""

    status: str
    catalog_tracks: int = Field(ge=0)


class TrackSearchResponse(BaseModel):
    """Catalog search response."""

    tracks: list[TrackSummary]
    total_catalog_tracks: int = Field(ge=0)


class RecommendationResponse(BaseModel):
    """Ranked recommendations and normalized effective weights."""

    recommendations: list[Recommendation]
    weights: SimilarityWeights
    total_catalog_tracks: int = Field(ge=0)

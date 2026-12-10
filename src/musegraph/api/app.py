"""FastAPI transport for catalog search and symbolic recommendation."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from musegraph.agents.planner import ChatPlanner
from musegraph.api.discovery import discovery_router
from musegraph.api.schemas import (
    CatalogStatus,
    RecommendationRequest,
    RecommendationResponse,
    SimilarityWeights,
    TrackSearchResponse,
)
from musegraph.catalog.passages import PassageRepository
from musegraph.catalog.repository import CatalogRepository
from musegraph.config import Settings


def create_app(catalog_path: Path | None = None) -> FastAPI:
    """Create an application with an injectable read-only catalog."""
    settings = Settings()
    repository = CatalogRepository(catalog_path or settings.catalog_path)
    application = FastAPI(
        title="MuseGraph API",
        version="0.1.0",
        description="Structure-aware symbolic music retrieval.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    planner = (
        ChatPlanner(
            settings.planner_url,
            settings.planner_model,
            settings.planner_api_key.get_secret_value() if settings.planner_api_key else None,
        )
        if settings.planner_url
        else None
    )
    application.include_router(discovery_router(PassageRepository(repository.path), planner))

    @application.get("/health", response_model=CatalogStatus)
    def health() -> CatalogStatus:
        try:
            count = repository.count()
        except (FileNotFoundError, OSError) as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return CatalogStatus(status="ok", catalog_tracks=count)

    @application.get("/tracks", response_model=TrackSearchResponse)
    def search_tracks(
        query: str = Query(default="", max_length=200),
        limit: int = Query(default=20, ge=1, le=50),
    ) -> TrackSearchResponse:
        try:
            return TrackSearchResponse(
                tracks=repository.search(query, limit),
                total_catalog_tracks=repository.count(),
            )
        except (FileNotFoundError, OSError) as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @application.post("/recommend", response_model=RecommendationResponse)
    def recommend(request: RecommendationRequest) -> RecommendationResponse:
        total = request.weights.total
        effective = SimilarityWeights(
            melody=request.weights.melody / total,
            harmony=request.weights.harmony / total,
            rhythm=request.weights.rhythm / total,
        )
        try:
            recommendations = repository.recommend(
                request.seed_track_ids,
                melody_weight=effective.melody,
                harmony_weight=effective.harmony,
                rhythm_weight=effective.rhythm,
                top_k=request.top_k,
            )
            count = repository.count()
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (FileNotFoundError, OSError) as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return RecommendationResponse(
            recommendations=recommendations,
            weights=effective,
            total_catalog_tracks=count,
        )

    return application


app = create_app()

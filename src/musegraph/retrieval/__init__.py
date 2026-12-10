"""Candidate generation and exact or versioned vector index operations."""

from musegraph.retrieval.similarity import (
    HarmonyNGramSimilarity,
    HarmonySimilarityConfig,
    MelodyNGramSimilarity,
    MelodySimilarityConfig,
    RhythmFeatureSimilarity,
    RhythmSimilarityConfig,
    SimilarityModel,
    SimilarityResult,
)

__all__ = [
    "HarmonyNGramSimilarity",
    "HarmonySimilarityConfig",
    "MelodyNGramSimilarity",
    "MelodySimilarityConfig",
    "RhythmFeatureSimilarity",
    "RhythmSimilarityConfig",
    "SimilarityModel",
    "SimilarityResult",
]

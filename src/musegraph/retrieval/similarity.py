"""Exact, interpretable handcrafted similarity baselines."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Hashable, Mapping, Sequence
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from musegraph.features.harmony.models import HarmonyAnalysis
from musegraph.features.melody.models import MelodyRepresentation
from musegraph.features.rhythm.models import RhythmFeatures


class SimilarityResult(BaseModel):
    """One ranked exact-search result with inspectable component scores."""

    model_config = ConfigDict(frozen=True)

    item_id: str
    score: float = Field(ge=0, le=1)
    components: dict[str, float]


class _WeightedConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    @property
    @abstractmethod
    def weights(self) -> dict[str, float]:
        """Return component weights by score name."""

    @model_validator(mode="after")
    def require_weight(self) -> Self:
        if sum(self.weights.values()) <= 0:
            raise ValueError("At least one similarity weight must be positive")
        return self


class MelodySimilarityConfig(_WeightedConfig):
    """Weights for interpretable melodic similarity evidence."""

    interval_ngram_size: int = Field(default=3, ge=1, le=8)
    interval_tfidf_weight: float = Field(default=0.40, ge=0)
    contour_edit_weight: float = Field(default=0.15, ge=0)
    interval_edit_weight: float = Field(default=0.15, ge=0)
    interval_dtw_weight: float = Field(default=0.15, ge=0)
    pitch_class_cosine_weight: float = Field(default=0.15, ge=0)

    @property
    def weights(self) -> dict[str, float]:
        return {
            "interval_tfidf": self.interval_tfidf_weight,
            "contour_edit": self.contour_edit_weight,
            "interval_edit": self.interval_edit_weight,
            "interval_dtw": self.interval_dtw_weight,
            "pitch_class_cosine": self.pitch_class_cosine_weight,
        }


class HarmonySimilarityConfig(_WeightedConfig):
    """Weights for functional harmonic similarity evidence."""

    roman_tfidf_weight: float = Field(default=0.55, ge=0)
    roman_edit_weight: float = Field(default=0.30, ge=0)
    transition_cosine_weight: float = Field(default=0.15, ge=0)

    @property
    def weights(self) -> dict[str, float]:
        return {
            "roman_tfidf": self.roman_tfidf_weight,
            "roman_edit": self.roman_edit_weight,
            "transition_cosine": self.transition_cosine_weight,
        }


class RhythmSimilarityConfig(_WeightedConfig):
    """Weights for normalized rhythmic similarity evidence."""

    ngram_tfidf_weight: float = Field(default=0.35, ge=0)
    onset_pattern_cosine_weight: float = Field(default=0.25, ge=0)
    ioi_dtw_weight: float = Field(default=0.20, ge=0)
    duration_dtw_weight: float = Field(default=0.10, ge=0)
    descriptor_similarity_weight: float = Field(default=0.10, ge=0)

    @property
    def weights(self) -> dict[str, float]:
        return {
            "ngram_tfidf": self.ngram_tfidf_weight,
            "onset_pattern_cosine": self.onset_pattern_cosine_weight,
            "ioi_dtw": self.ioi_dtw_weight,
            "duration_dtw": self.duration_dtw_weight,
            "descriptor_similarity": self.descriptor_similarity_weight,
        }


class SimilarityModel[RepresentationT](ABC):
    """Common fit/query interface for handcrafted retrieval models."""

    def __init__(self) -> None:
        self._items: dict[str, RepresentationT] = {}

    def fit(self, items: Mapping[str, RepresentationT]) -> Self:
        """Index an in-memory corpus deterministically."""
        if not items:
            raise ValueError("Similarity corpus cannot be empty")
        self._items = dict(sorted(items.items()))
        self._fit(self._items)
        return self

    @abstractmethod
    def _fit(self, items: Mapping[str, RepresentationT]) -> None:
        """Fit model-specific corpus statistics."""

    @abstractmethod
    def score(self, query: RepresentationT, candidate: RepresentationT) -> dict[str, float]:
        """Return named similarity components in the range [0, 1]."""

    def query(
        self,
        query: RepresentationT,
        *,
        top_k: int = 10,
        exclude_id: str | None = None,
    ) -> list[SimilarityResult]:
        """Rank an indexed corpus by weighted exact similarity."""
        if top_k < 1:
            raise ValueError("top_k must be positive")
        results: list[SimilarityResult] = []
        for item_id, candidate in self._items.items():
            if item_id == exclude_id:
                continue
            components = self.score(query, candidate)
            results.append(
                SimilarityResult(
                    item_id=item_id,
                    score=self._combine(components),
                    components=components,
                )
            )
        return sorted(results, key=lambda result: (-result.score, result.item_id))[:top_k]

    @abstractmethod
    def _combine(self, components: Mapping[str, float]) -> float:
        """Combine component similarities into the model score."""


class _TfidfIndex:
    def __init__(self) -> None:
        self.document_count = 0
        self.idf: dict[str, float] = {}

    def fit(self, documents: Sequence[Sequence[str]]) -> None:
        self.document_count = len(documents)
        frequencies = Counter(token for document in documents for token in set(document))
        self.idf = {
            token: math.log((1 + self.document_count) / (1 + count)) + 1
            for token, count in frequencies.items()
        }

    def vector(self, tokens: Sequence[str]) -> dict[str, float]:
        counts = Counter(tokens)
        vector = {token: count * self.idf.get(token, 0.0) for token, count in counts.items()}
        norm = math.sqrt(sum(value * value for value in vector.values()))
        return {token: value / norm for token, value in vector.items()} if norm else {}

    def similarity(self, left: Sequence[str], right: Sequence[str]) -> float:
        left_vector = self.vector(left)
        right_vector = self.vector(right)
        return sum(value * right_vector.get(token, 0.0) for token, value in left_vector.items())


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    denominator = math.sqrt(sum(value * value for value in left)) * math.sqrt(
        sum(value * value for value in right)
    )
    return max(0.0, min(1.0, numerator / denominator)) if denominator else 0.0


def _edit_similarity(left: Sequence[Hashable], right: Sequence[Hashable]) -> float:
    if not left and not right:
        return 1.0
    previous = list(range(len(right) + 1))
    for left_index, left_value in enumerate(left, start=1):
        current = [left_index]
        for right_index, right_value in enumerate(right, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[right_index] + 1,
                    previous[right_index - 1] + (left_value != right_value),
                )
            )
        previous = current
    return 1.0 - previous[-1] / max(len(left), len(right))


def _dtw_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    previous = [math.inf] * (len(right) + 1)
    previous[0] = 0.0
    for left_value in left:
        current = [math.inf] * (len(right) + 1)
        for index, right_value in enumerate(right, start=1):
            cost = abs(left_value - right_value)
            current[index] = cost + min(current[index - 1], previous[index], previous[index - 1])
        previous = current
    normalized_cost = previous[-1] / (len(left) + len(right))
    return 1.0 / (1.0 + normalized_cost)


def _ngrams(values: Sequence[object], size: int) -> tuple[str, ...]:
    if not values:
        return ()
    actual_size = min(size, len(values))
    return tuple(
        ":".join(str(value) for value in values[index : index + actual_size])
        for index in range(len(values) - actual_size + 1)
    )


def _weighted(components: Mapping[str, float], weights: Mapping[str, float]) -> float:
    denominator = sum(weights.values())
    if denominator <= 0:
        raise ValueError("Similarity weights must sum to a positive value")
    value = sum(components[name] * weight for name, weight in weights.items()) / denominator
    return max(0.0, min(1.0, value))


class MelodyNGramSimilarity(SimilarityModel[MelodyRepresentation]):
    """Interval TF-IDF plus contour, edit, DTW, and pitch-distribution evidence."""

    def __init__(self, config: MelodySimilarityConfig | None = None) -> None:
        super().__init__()
        resolved_config = config or MelodySimilarityConfig()
        self.ngram_size = resolved_config.interval_ngram_size
        self._tfidf = _TfidfIndex()
        self.weights = resolved_config.weights

    def _tokens(self, item: MelodyRepresentation) -> tuple[str, ...]:
        return _ngrams(item.intervals, self.ngram_size)

    def _fit(self, items: Mapping[str, MelodyRepresentation]) -> None:
        self._tfidf.fit([self._tokens(item) for item in items.values()])

    def score(
        self, query: MelodyRepresentation, candidate: MelodyRepresentation
    ) -> dict[str, float]:
        query_histogram = [query.pitch_classes.count(pitch_class) for pitch_class in range(12)]
        candidate_histogram = [
            candidate.pitch_classes.count(pitch_class) for pitch_class in range(12)
        ]
        return {
            "interval_tfidf": self._tfidf.similarity(self._tokens(query), self._tokens(candidate)),
            "contour_edit": _edit_similarity(query.contour, candidate.contour),
            "interval_edit": _edit_similarity(query.intervals, candidate.intervals),
            "interval_dtw": _dtw_similarity(query.intervals, candidate.intervals),
            "pitch_class_cosine": _cosine(query_histogram, candidate_histogram),
        }

    def _combine(self, components: Mapping[str, float]) -> float:
        return _weighted(components, self.weights)


class HarmonyNGramSimilarity(SimilarityModel[HarmonyAnalysis]):
    """Functional chord n-gram, sequence-edit, and transition similarity."""

    def __init__(self, config: HarmonySimilarityConfig | None = None) -> None:
        super().__init__()
        resolved_config = config or HarmonySimilarityConfig()
        self._tfidf = _TfidfIndex()
        self.weights = resolved_config.weights
        self._transition_vocabulary: tuple[tuple[str, str], ...] = ()

    def _fit(self, items: Mapping[str, HarmonyAnalysis]) -> None:
        self._tfidf.fit([item.chord_bigrams for item in items.values()])
        self._transition_vocabulary = tuple(
            sorted(
                {
                    (transition.source, transition.target)
                    for item in items.values()
                    for transition in item.transitions
                }
            )
        )

    def _transition_vector(self, item: HarmonyAnalysis) -> list[float]:
        counts = {(value.source, value.target): value.count for value in item.transitions}
        return [float(counts.get(transition, 0)) for transition in self._transition_vocabulary]

    def score(self, query: HarmonyAnalysis, candidate: HarmonyAnalysis) -> dict[str, float]:
        return {
            "roman_tfidf": self._tfidf.similarity(query.chord_bigrams, candidate.chord_bigrams),
            "roman_edit": _edit_similarity(query.roman_numerals, candidate.roman_numerals),
            "transition_cosine": _cosine(
                self._transition_vector(query), self._transition_vector(candidate)
            ),
        }

    def _combine(self, components: Mapping[str, float]) -> float:
        return _weighted(components, self.weights)


class RhythmFeatureSimilarity(SimilarityModel[RhythmFeatures]):
    """Rhythmic n-gram, onset-grid, sequence-DTW, and descriptor similarity."""

    def __init__(self, config: RhythmSimilarityConfig | None = None) -> None:
        super().__init__()
        resolved_config = config or RhythmSimilarityConfig()
        self._tfidf = _TfidfIndex()
        self.weights = resolved_config.weights

    def _fit(self, items: Mapping[str, RhythmFeatures]) -> None:
        self._tfidf.fit([item.rhythmic_ngrams for item in items.values()])

    def score(self, query: RhythmFeatures, candidate: RhythmFeatures) -> dict[str, float]:
        density_ratio = min(query.note_density_per_beat, candidate.note_density_per_beat) / max(
            query.note_density_per_beat, candidate.note_density_per_beat, 1e-9
        )
        syncopation_similarity = 1.0 - abs(query.syncopation_proxy - candidate.syncopation_proxy)
        meter_similarity = float(
            (query.numerator, query.denominator) == (candidate.numerator, candidate.denominator)
        )
        descriptor = (density_ratio + syncopation_similarity + meter_similarity) / 3
        return {
            "ngram_tfidf": self._tfidf.similarity(query.rhythmic_ngrams, candidate.rhythmic_ngrams),
            "onset_pattern_cosine": _cosine(query.onset_pattern, candidate.onset_pattern),
            "ioi_dtw": _dtw_similarity(
                query.normalized_inter_onset_intervals,
                candidate.normalized_inter_onset_intervals,
            ),
            "duration_dtw": _dtw_similarity(
                query.normalized_durations, candidate.normalized_durations
            ),
            "descriptor_similarity": descriptor,
        }

    def _combine(self, components: Mapping[str, float]) -> float:
        return _weighted(components, self.weights)

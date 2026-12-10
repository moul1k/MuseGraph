"""Frozen-query comparison of track-level and passage-level retrieval."""

from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from random import Random
from time import perf_counter
from typing import Required, TypedDict

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from musegraph.catalog.passages import PassageQuery, PassageRepository
from musegraph.retrieval.passages import BeatRange


class LabeledMatch(BaseModel):
    """One relevant track and its annotated occurrence."""

    track_id: str = Field(min_length=1)
    beats: BeatRange


class BenchmarkCase(BaseModel):
    """One query with one or more judged relevant passages."""

    track_id: str = Field(min_length=1)
    beats: BeatRange
    matches: tuple[LabeledMatch, ...] = Field(min_length=1)
    slice: str | None = None

    @model_validator(mode="after")
    def reject_seed_match(self) -> "BenchmarkCase":
        if any(match.track_id == self.track_id for match in self.matches):
            raise ValueError("The query recording cannot be its own reference match.")
        return self


class BenchmarkManifest(BaseModel):
    """Evaluation inputs referencing immutable catalog track IDs."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    cases: tuple[BenchmarkCase, ...] = Field(min_length=1)
    k: int = Field(default=10, ge=1, le=20)


def _iou(left: BeatRange, right: BeatRange) -> float:
    intersection = max(0.0, min(left.end, right.end) - max(left.start, right.start))
    return intersection / (max(left.end, right.end) - min(left.start, right.start))


class _QueryScore(TypedDict, total=False):
    query_track: Required[str]
    slice: str | None
    baseline_recall: Required[float]
    passage_recall: Required[float]
    baseline_rr: Required[float]
    passage_rr: Required[float]
    localized_recall: Required[float]


def evaluate_passages(
    catalog: Path,
    manifest: BenchmarkManifest,
    *,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, object]:
    """Compute macro Recall@K, reciprocal rank and localized recall."""
    with duckdb.connect(str(catalog), read_only=True) as connection:
        catalog_ids = {
            row[0] for row in connection.execute("SELECT track_id FROM tracks").fetchall()
        }
    reference_ids = {case.track_id for case in manifest.cases} | {
        match.track_id for case in manifest.cases for match in case.matches
    }
    missing = reference_ids - catalog_ids
    if missing:
        raise ValueError(f"The benchmark references {len(missing)} tracks absent from the catalog.")
    repository = PassageRepository(catalog)
    baseline_recall = passage_recall = baseline_rr = passage_rr = localized = 0.0
    baseline_latency: list[float] = []
    passage_latency: list[float] = []
    per_query: list[_QueryScore] = []
    for query in manifest.cases:
        expected = {match.track_id for match in query.matches}
        start = perf_counter()
        baseline = repository.recommend(
            [query.track_id],
            melody_weight=1,
            harmony_weight=0,
            rhythm_weight=0,
            top_k=manifest.k,
        )
        baseline_latency.append((perf_counter() - start) * 1000)
        start = perf_counter()
        hits = repository.retrieve(
            PassageQuery(track_id=query.track_id, beats=query.beats, top_k=manifest.k)
        )
        passage_latency.append((perf_counter() - start) * 1000)
        baseline_ids = [hit.track.track_id for hit in baseline]
        passage_ids = [hit.track.track_id for hit in hits]
        localized_ids = {
            hit.track.track_id
            for hit in hits
            if any(
                hit.track.track_id == label.track_id
                and _iou(hit.evidence.match, label.beats) >= 0.5
                for label in query.matches
            )
        }
        score = _QueryScore(
            query_track=query.track_id,
            slice=query.slice,
            baseline_recall=len(expected.intersection(baseline_ids)) / len(expected),
            passage_recall=len(expected.intersection(passage_ids)) / len(expected),
            baseline_rr=_reciprocal_rank(baseline_ids, expected),
            passage_rr=_reciprocal_rank(passage_ids, expected),
            localized_recall=len(localized_ids) / len(expected),
        )
        per_query.append(score)
        baseline_recall += score["baseline_recall"]
        passage_recall += score["passage_recall"]
        baseline_rr += score["baseline_rr"]
        passage_rr += score["passage_rr"]
        localized += score["localized_recall"]
        if progress is not None:
            progress(len(per_query), len(manifest.cases))
    count = len(manifest.cases)
    return {
        "benchmark": manifest.name,
        "queries": count,
        "catalog_tracks": len(catalog_ids),
        "k": manifest.k,
        "whole_track": _metrics(baseline_recall, baseline_rr, baseline_latency),
        "passage": {
            **_metrics(passage_recall, passage_rr, passage_latency),
            "localized_recall_iou_0_5": localized / count,
        },
        "slices": {
            label: _slice_scores([score for score in per_query if score.get("slice") == label])
            for label in sorted({case.slice for case in manifest.cases if case.slice is not None})
        },
        "paired_recall_delta": _paired_delta(per_query),
        "per_query": per_query,
    }


def _slice_scores(scores: list[_QueryScore]) -> dict[str, float | int]:
    return {
        "queries": len(scores),
        "whole_track_recall": sum(score["baseline_recall"] for score in scores) / len(scores),
        "passage_recall": sum(score["passage_recall"] for score in scores) / len(scores),
        "localized_recall": sum(score["localized_recall"] for score in scores) / len(scores),
    }


def _paired_delta(scores: list[_QueryScore]) -> dict[str, float | int | list[float] | None]:
    """Bootstrap whole query recordings so their early/late cases stay together."""
    grouped: dict[str, list[float]] = defaultdict(list)
    for score in scores:
        grouped[score["query_track"]].append(score["passage_recall"] - score["baseline_recall"])
    groups = [(sum(values), len(values)) for values in grouped.values()]
    estimate = sum(value for value, _ in groups) / len(scores)
    if len(groups) < 2:
        return {"estimate": estimate, "query_recordings": len(groups), "ci_95": None}
    rng = Random(909)
    samples = []
    for _ in range(2000):
        draws = rng.choices(groups, k=len(groups))
        samples.append(sum(value for value, _ in draws) / sum(count for _, count in draws))
    samples.sort()
    return {
        "estimate": estimate,
        "query_recordings": len(groups),
        "ci_95": [samples[49], samples[1949]],
    }


def _reciprocal_rank(ids: list[str], relevant: set[str]) -> float:
    return next((1 / rank for rank, item in enumerate(ids, start=1) if item in relevant), 0.0)


def _metrics(recall_sum: float, rr_sum: float, timings: list[float]) -> dict[str, float]:
    count = len(timings)
    return {
        "recall": recall_sum / count,
        "mrr": rr_sum / count,
        "p95_ms": round(sorted(timings)[(95 * count - 1) // 100], 2),
    }

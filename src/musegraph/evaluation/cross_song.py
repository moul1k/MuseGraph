"""Held-out, cross-work structural relevance from publisher-labeled melodies."""

from bisect import bisect_left
from collections import defaultdict
from hashlib import sha256
from math import log2
from pathlib import Path
from random import Random

from pydantic import BaseModel, ConfigDict, Field, model_validator

from musegraph.catalog.passages import PassageQuery, PassageRepository
from musegraph.evaluation.pop909 import PHRASE_NOTES, named_melodies
from musegraph.retrieval.passages import BeatRange


class CrossSongCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track_id: str
    work: str
    beats: BeatRange
    relevance: dict[str, int] = Field(min_length=1)


class CrossSongManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    works: dict[str, str]
    cases: list[CrossSongCase] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_labels(self) -> "CrossSongManifest":
        if len(set(self.works.values())) != len(self.works):
            raise ValueError("Candidate IDs must represent distinct works.")
        if len({case.work for case in self.cases}) != len(self.cases):
            raise ValueError("Use one query per source work.")
        for case in self.cases:
            if self.works.get(case.track_id) != case.work or any(
                candidate not in self.works or candidate == case.track_id or grade not in (1, 2)
                for candidate, grade in case.relevance.items()
            ):
                raise ValueError("Each grade must reference a different labeled work.")
        return self


def build_cross_song(
    catalog: Path, midi_root: Path, excluded_works: set[str], *, limit: int = 40
) -> CrossSongManifest:
    """Build labels from canonical parts before running either retrieval method."""
    named, _ = named_melodies(catalog, midi_root, canonical_only=True)
    named = {work: part for work, part in named.items() if work not in excluded_works}
    phrases: dict[str, list[tuple[tuple[int, ...], BeatRange]]] = {}
    by_signature: dict[tuple[int, tuple[int, ...]], set[str]] = defaultdict(set)
    exact: dict[tuple[int, ...], set[str]] = defaultdict(set)
    for work, part in named.items():
        phrases[work] = [(token, span) for token, span in part.phrases() if len(set(token)) >= 3]
        for token, _ in phrases[work]:
            exact[token].add(work)
            for offset in range(len(token)):
                by_signature[offset, token[:offset] + token[offset + 1 :]].add(work)
    cases = []
    ordered = sorted(named, key=lambda work: sha256(f"cross-song-v1/{work}".encode()).digest())
    for work in ordered:
        part = named[work]
        for token, span in sorted(
            phrases[work], key=lambda phrase: sha256(f"{work}/{phrase[1].start}".encode()).digest()
        ):
            note_count = bisect_left(part.indexed_onsets, span.end) - bisect_left(
                part.indexed_onsets, span.start
            )
            if note_count != PHRASE_NOTES:
                continue
            near = set().union(
                *(
                    by_signature[offset, token[:offset] + token[offset + 1 :]]
                    for offset in range(len(token))
                )
            ) - {work}
            if not 2 <= len(near) <= 20:
                continue
            cases.append(
                CrossSongCase(
                    track_id=part.track_id,
                    work=work,
                    beats=span,
                    relevance={
                        named[other].track_id: 2 if other in exact[token] else 1
                        for other in sorted(near)
                    },
                )
            )
            break
        if len(cases) == limit:
            break
    return CrossSongManifest(
        name="pop909-cross-work-intervals-v1",
        works={part.track_id: work for work, part in sorted(named.items())},
        cases=cases,
    )


def ranking_metrics(ranked: list[str], relevance: dict[str, int], k: int) -> dict[str, float]:
    """Evaluate a ranked list against fixed graded labels at a cutoff."""
    unique = list(dict.fromkeys(ranked))[:k]
    grades = [relevance.get(track_id, 0) for track_id in unique]
    ideal = sorted(relevance.values(), reverse=True)[:k]
    actual_gain = sum((2**grade - 1) / log2(index + 2) for index, grade in enumerate(grades))
    ideal_gain = sum((2**grade - 1) / log2(index + 2) for index, grade in enumerate(ideal))
    found = sum(grade > 0 for grade in grades)
    return {
        "ndcg": actual_gain / ideal_gain if ideal_gain else 0.0,
        "recall": found / len(relevance) if relevance else 0.0,
        "hit_rate": float(found > 0),
    }


def evaluate_cross_song(catalog: Path, manifest: CrossSongManifest) -> dict[str, object]:
    """Compare whole-track cosine and exact passage search on the same candidate pool."""
    repo = PassageRepository(catalog)
    results = []
    scores: dict[str, list[dict[str, float]]] = {"whole": [], "passage": []}
    for case in manifest.cases:
        eligible = set(manifest.works) - {case.track_id}
        whole = repo.recommend(
            [case.track_id],
            melody_weight=1,
            harmony_weight=0,
            rhythm_weight=0,
            top_k=10,
            eligible_ids=eligible,
        )
        passage = repo.retrieve(
            PassageQuery(track_id=case.track_id, beats=case.beats), eligible_ids=eligible
        )
        whole_score = ranking_metrics([hit.track.track_id for hit in whole], case.relevance, 10)
        passage_score = ranking_metrics([hit.track.track_id for hit in passage], case.relevance, 10)
        scores["whole"].append(whole_score)
        scores["passage"].append(passage_score)
        results.append(
            {
                "work": case.work,
                "positives": len(case.relevance),
                "whole": whole_score,
                "passage": passage_score,
            }
        )
    summary = {
        mode: {
            metric: sum(record[metric] for record in scores[mode]) / len(results)
            for metric in ("ndcg", "recall", "hit_rate")
        }
        for mode in ("whole", "passage")
    }
    paired = [
        passage["ndcg"] - whole["ndcg"]
        for passage, whole in zip(scores["passage"], scores["whole"], strict=True)
    ]
    rng = Random(909)
    samples = sorted(sum(rng.choices(paired, k=len(paired))) / len(paired) for _ in range(2000))
    return {
        "cases": len(results),
        "candidate_works": len(manifest.works),
        "summary": summary,
        "paired_ndcg_delta": sum(paired) / len(paired),
        "paired_ndcg_95_interval": [samples[50], samples[1949]],
        "queries": results,
    }

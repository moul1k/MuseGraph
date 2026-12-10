"""Validate and score blinded pairwise listener ballots."""

from collections import Counter
from pathlib import Path
from random import Random
from statistics import mean
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Choice = Literal["a", "b", "tie", "skip"]


class _Excerpt(BaseModel):
    clip: str


class _Trial(BaseModel):
    id: str
    passage: _Excerpt
    whole_track: _Excerpt


class StudyKey(BaseModel):
    """Organizer's mapping of opaque clip IDs to rankers."""

    study: str
    trials: list[_Trial] = Field(min_length=1)


class Rating(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    order: tuple[str, str]
    choice: Choice


class Ballot(BaseModel):
    """Responses for one session in the listener's randomized order."""

    model_config = ConfigDict(extra="forbid")

    study: str
    session: UUID
    responses: list[Rating] = Field(min_length=1)


def analyze_ballots(key: StudyKey, ballots: list[Ballot]) -> dict[str, object]:
    """Aggregate complete ballots and bootstrap the fixed-trial listener mean."""
    trials = {item.id: item for item in key.trials}
    if len(trials) != len(key.trials) or any(
        item.passage.clip == item.whole_track.clip for item in key.trials
    ):
        raise ValueError("The organizer key has invalid comparison IDs.")

    sessions: dict[UUID, Ballot] = {}
    overall: Counter[str] = Counter()
    per_trial: dict[str, Counter[str]] = {trial_id: Counter() for trial_id in trials}
    listener_scores = []
    for ballot in ballots:
        if ballot.session in sessions:
            if sessions[ballot.session] != ballot:
                raise ValueError(f"Conflicting exports for session {ballot.session}.")
            continue
        if ballot.study != key.study or len(ballot.responses) != len(trials):
            raise ValueError(f"Wrong study version or incomplete session {ballot.session}.")
        if {row.id for row in ballot.responses} != trials.keys():
            raise ValueError(f"Invalid comparison IDs in session {ballot.session}.")
        sessions[ballot.session] = ballot
        scores = []
        for row in ballot.responses:
            trial = trials[row.id]
            if set(row.order) != {trial.passage.clip, trial.whole_track.clip}:
                raise ValueError(f"Invalid candidate order for {row.id} in {ballot.session}.")
            if row.choice in ("a", "b"):
                winner = (
                    "passage"
                    if row.order[int(row.choice == "b")] == trial.passage.clip
                    else "whole_track"
                )
                scores.append(float(winner == "passage"))
                overall[f"position_{row.choice}"] += 1
            else:
                winner = row.choice
                if winner == "tie":
                    scores.append(0.5)
            overall[winner] += 1
            per_trial[row.id][winner] += 1
        if scores:
            listener_scores.append(mean(scores))

    if len(listener_scores) >= 2:
        rng = Random(909)
        draws = sorted(
            mean(rng.choices(listener_scores, k=len(listener_scores))) for _ in range(2000)
        )
        interval: list[float] | None = [draws[50], draws[1949]]
    else:
        interval = None
    return {
        "study": key.study,
        "ballots": len(sessions),
        "listeners_with_ratings": len(listener_scores),
        "choice_counts": {
            name: overall[name] for name in ("passage", "whole_track", "tie", "skip")
        },
        "preferred_positions": {side: overall[f"position_{side}"] for side in ("a", "b")},
        "listener_mean_passage_preference": mean(listener_scores) if listener_scores else None,
        "listener_bootstrap_95_interval": interval,
        "per_trial": per_trial,
    }


def load_ballots(directory: Path) -> list[Ballot]:
    """Parse ballot exports, preserving the filename in validation errors."""
    ballots = []
    for path in sorted(directory.glob("*.json")):
        try:
            payload = path.read_bytes()
            if payload.lstrip().startswith(b"["):
                ballots.extend(TypeAdapter(list[Ballot]).validate_json(payload))
            else:
                ballots.append(Ballot.model_validate_json(payload))
        except ValueError as error:
            raise ValueError(f"Invalid listener ballot {path.name}: {error}") from error
    return ballots

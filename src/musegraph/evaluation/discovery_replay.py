"""Replay labeled conversations through competing discovery policies."""

from collections.abc import Callable
from pathlib import Path
from statistics import quantiles
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from musegraph.agents.discovery import DiscoveryState, DiscoveryTurn, TurnOutcome, run_turn
from musegraph.agents.planner import Planner, PlannerUnavailable
from musegraph.agents.workflow import run_agent
from musegraph.catalog.passages import PassageRepository
from musegraph.retrieval.passages import BeatRange


class ReplayTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    status: Literal["ok", "clarify"] = "ok"
    focus: Literal["melody", "harmony", "rhythm"] | None = None
    contrast: bool | None = None
    distinct_artist: bool = False
    exclude_previous_artist: int | None = Field(default=None, ge=1)
    retain_exclusions: bool = False
    pivot: int | None = Field(default=None, ge=1)
    explain: int | None = Field(default=None, ge=1)
    min_hits: int = Field(default=0, ge=0, le=10)
    seed: str | None = None
    beats: BeatRange | None = None
    preserve_state: bool = False
    retain_exclusion_from: int | None = Field(default=None, ge=1)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    category: str
    seed: str | None = None
    shortlist_size: int | None = Field(default=None, ge=1, le=960)
    turns: list[ReplayTurn] = Field(min_length=1)


def _seed_id(repository: PassageRepository, title: str) -> str:
    exact = [track.track_id for track in repository.search(title, 50) if track.title == title]
    if len(exact) != 1:
        raise ValueError(f"Evaluation seed must resolve uniquely: {title}")
    return exact[0]


def _check(
    spec: ReplayTurn,
    outcome: TurnOutcome,
    previous: DiscoveryState | None,
    repository: PassageRepository,
    seed_id: str | None,
    retained_artist: str | None = None,
) -> tuple[list[str], bool, bool]:
    state = outcome.state
    query = state.query if state else None
    hits = state.hits if state else ()
    prior = previous.hits if previous else ()
    failures: list[str] = []

    def check(passed: bool, label: str) -> None:
        if not passed:
            failures.append(label)

    check(outcome.status == spec.status, "status")
    if spec.preserve_state:
        check(state == previous, "state changed")
    if spec.focus:
        check(bool(query and query.focus == spec.focus), "focus")
    if spec.seed:
        check(bool(query and query.track_id == _seed_id(repository, spec.seed)), "seed lookup")
    if spec.beats:
        check(bool(query and query.beats == spec.beats), "beat range")
    if spec.pivot:
        check(
            bool(
                query
                and len(prior) >= spec.pivot
                and query.track_id == prior[spec.pivot - 1].track.track_id
            ),
            "result pivot",
        )
    if spec.explain:
        check(
            len(prior) >= spec.explain and outcome.explained == prior[spec.explain - 1],
            "referenced evidence",
        )
    check(len(hits) >= spec.min_hits, "result count")

    excluded: set[str] = set()
    if spec.retain_exclusion_from is not None:
        if retained_artist is None:
            failures.append("missing retained exclusion source")
        else:
            excluded.add(retained_artist)
    if spec.retain_exclusions and previous:
        excluded.update(previous.query.excluded_artists)
    if spec.exclude_previous_artist:
        index = spec.exclude_previous_artist - 1
        if len(prior) > index:
            excluded.add(prior[index].track.artist)
        else:
            failures.append("missing exclusion reference")
    if excluded:
        check(bool(query and excluded <= set(query.excluded_artists)), "artist exclusion state")
    if spec.distinct_artist and (query or seed_id):
        track_id = query.track_id if query else seed_id
        assert track_id is not None
        excluded.add(repository.track(track_id).artist)
        check(bool(state and state.different_artist), "different artist state")
    excluded_normalized = {artist.strip().lower() for artist in excluded}
    constraint = not any(hit.track.artist.strip().lower() in excluded_normalized for hit in hits)
    if spec.contrast is not None:
        check(bool(query and query.different_harmony == spec.contrast), "harmony contrast state")
        if spec.contrast:
            constraint &= all(hit.harmony is not None and hit.harmony <= 0.5 for hit in hits)
    check(constraint, "returned constraint violation")
    evidence = all(
        hit.evidence.query.end > hit.evidence.query.start
        and hit.evidence.match.end > hit.evidence.match.start
        and 0 <= hit.evidence.matched_intervals <= hit.evidence.query_intervals
        for hit in hits
    )
    check(evidence, "invalid alignment evidence")
    return failures, constraint, evidence


def evaluate_discovery(
    catalog: Path,
    scenarios: list[Scenario],
    planner: Planner,
    *,
    progress: Callable[[str], None] = lambda _: None,
) -> dict[str, object]:
    """Run fixed turns through three policies with independent conversation states."""
    full_repository = PassageRepository(catalog)
    modes = ("grammar", "planner", "planner_retry")
    summaries: dict[str, object] = {}
    records: list[dict[str, object]] = []
    for mode in modes:
        durations: list[float] = []
        categories: dict[str, list[int]] = {}
        retention_checks = retention_passes = 0
        turn_passes = scenario_passes = retrievals = retries = violations = tokens = (
            model_errors
        ) = 0
        for scenario in scenarios:
            repository = (
                PassageRepository(catalog, shortlist_size=scenario.shortlist_size)
                if scenario.shortlist_size
                else full_repository
            )
            seed = _seed_id(repository, scenario.seed) if scenario.seed else None
            state = None
            requested_exclusions: dict[int, str] = {}
            passed = True
            for index, expected in enumerate(scenario.turns):
                turn = DiscoveryTurn(
                    message=expected.message, track_id=seed if index == 0 else None
                )
                start = perf_counter()
                try:
                    outcome = (
                        run_turn(repository, turn, state)
                        if mode == "grammar"
                        else run_agent(
                            repository, turn, state, planner, retry=mode == "planner_retry"
                        )
                    )
                except PlannerUnavailable as error:
                    outcome = TurnOutcome(state, "error", str(error))
                    model_errors += 1
                elapsed = perf_counter() - start
                durations.append(elapsed)
                if expected.exclude_previous_artist and state:
                    reference = expected.exclude_previous_artist - 1
                    if len(state.hits) > reference:
                        requested_exclusions[index + 1] = state.hits[reference].track.artist
                failures, constraint, _ = _check(
                    expected,
                    outcome,
                    state,
                    repository,
                    seed,
                    requested_exclusions.get(expected.retain_exclusion_from or 0),
                )
                if expected.retain_exclusion_from is not None:
                    retention_checks += 1
                    retention_passes += (
                        constraint
                        and "artist exclusion state" not in failures
                        and "missing retained exclusion source" not in failures
                        and outcome.status == expected.status
                    )
                state = outcome.state
                passed &= not failures
                turn_passes += not failures
                violations += not constraint
                tokens += outcome.model_tokens
                retrievals += outcome.retrieval_calls
                retries += outcome.retrieval_calls > 1
                records.append(
                    {
                        "mode": mode,
                        "scenario": scenario.id,
                        "turn": index + 1,
                        "status": outcome.status,
                        "failures": failures,
                        "elapsed_seconds": round(elapsed, 4),
                        "trace": outcome.trace,
                        "hit_count": len(state.hits) if state else 0,
                        "retrieval_calls": outcome.retrieval_calls,
                        "result_ids": [hit.track.track_id for hit in state.hits] if state else [],
                    }
                )
            scenario_passes += passed
            counts = categories.setdefault(scenario.category, [0, 0])
            counts[0] += passed
            counts[1] += 1
            progress(f"{mode}: {scenario.id} {'pass' if passed else 'fail'}")
        summaries[mode] = {
            "scenarios_passed": scenario_passes,
            "turns_passed": turn_passes,
            "turns": len(durations),
            "p95_seconds": round(
                quantiles(durations, n=20, method="inclusive")[-1]
                if len(durations) > 1
                else durations[0],
                3,
            ),
            "constraint_violation_turns": violations,
            "retrieval_calls": retrievals,
            "retry_turns": retries,
            "model_tokens": tokens,
            "model_errors": model_errors,
            "retention_checks": retention_checks,
            "retention_passes": retention_passes,
            "by_category": categories,
        }
    return {
        "catalog_tracks": full_repository.count(),
        "scenarios": len(scenarios),
        "summary": summaries,
        "turns": records,
    }

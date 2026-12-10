"""Resolve and execute a typed plan using the exact passage retriever."""

import re
from dataclasses import replace

from musegraph.agents.discovery import (
    DiscoveryState,
    DiscoveryTurn,
    TurnOutcome,
    explain_hit,
    run_turn,
)
from musegraph.agents.planner import Planner
from musegraph.catalog.passages import PassageIndexUnavailable, PassageQuery, PassageRepository
from musegraph.catalog.repository import TrackSummary
from musegraph.retrieval.passages import BeatRange, PassageHit

EXPANDED_SHORTLIST = 960
_SEED_TITLE = re.compile(
    r"^(?:use (.+?) as (?:the )?seed\b|find .+?\b(?:similar|matching) .+? to (.+?)[.?!]*$)",
    re.IGNORECASE,
)


def _hit(hits: tuple[PassageHit, ...], number: int) -> PassageHit:
    if number > len(hits):
        raise ValueError(f"Result {number} is not in the previous list.")
    return hits[number - 1]


def _resolve_title(repository: PassageRepository, title: str) -> TrackSummary:
    candidates = repository.search(title, 10)
    exact = [track for track in candidates if track.title.casefold() == title.casefold()]
    if len(exact) == 1:
        return exact[0]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise ValueError(f"No catalog track matches “{title}”. Try searching by title or artist.")
    choices = ", ".join(f"{track.title} by {track.artist}" for track in (exact or candidates)[:3])
    raise ValueError(f"Which “{title}” did you mean? Select a seed from the catalog ({choices}).")


def _verified(hits: list[PassageHit], query: PassageQuery) -> tuple[PassageHit, ...]:
    excluded = {artist.strip().lower() for artist in query.excluded_artists}
    return tuple(
        hit
        for hit in hits
        if hit.track.track_id != query.track_id
        and hit.track.artist.strip().lower() not in excluded
        and (not query.different_harmony or (hit.harmony is not None and hit.harmony <= 0.5))
    )


def run_agent(
    repository: PassageRepository,
    turn: DiscoveryTurn,
    previous: DiscoveryState | None,
    planner: Planner,
    *,
    retry: bool = True,
) -> TurnOutcome:
    """Route known commands directly and broaden a thin shortlist at most once."""
    trace = ["Recognized a supported discovery command."]
    calls = 0

    def search(query: PassageQuery, different_artist: bool) -> list[PassageHit]:
        nonlocal calls
        if different_artist:
            artist = repository.track(query.track_id).artist
            query = PassageQuery.model_validate(
                {
                    **query.model_dump(),
                    "excluded_artists": tuple(dict.fromkeys((*query.excluded_artists, artist))),
                }
            )
        trace.append("Searched for exact passage alignments.")
        calls += 1
        hits = _verified(repository.retrieve(query), query)
        if retry and len(hits) < query.top_k and repository.shortlist_size < EXPANDED_SHORTLIST:
            trace.append("Expanded the shortlist while keeping all constraints.")
            calls += 1
            broader = _verified(
                repository.retrieve(query, shortlist_size=EXPANDED_SHORTLIST), query
            )
            hits = broader if len(broader) >= len(hits) else hits
        trace.append("Checked the returned matches against the active constraints.")
        return list(hits)

    known = run_turn(
        repository,
        turn,
        previous,
        retrieve=lambda query: search(query, bool(previous and previous.different_artist)),
    )
    if not known.needs_planning:
        if known.explained:
            trace.append("Read alignment evidence from the previous results.")
        return replace(known, trace=tuple(trace), retrieval_calls=calls)

    trace[:] = ["Parsed the request into a structured plan."]
    plan, tokens = planner.plan(turn, previous)
    prior_hits = previous.hits if previous else ()
    try:
        if plan.action == "clarify":
            raise ValueError("Specify a seed and which melody, rhythm, or harmony to match.")
        explained = _hit(prior_hits, plan.why) if plan.why is not None else None
        if plan.action == "explain":
            if explained is None:
                raise ValueError("Which result should I explain?")
            trace.append("Read alignment evidence from the previous results.")
            return TurnOutcome(
                previous, "ok", explain_hit(explained), explained, tuple(trace), tokens
            )

        query = previous.query if previous else None
        track_id = turn.track_id or (query.track_id if query else None)
        beats = query.beats if query and track_id == query.track_id else None
        named = _SEED_TITLE.match(turn.message)
        title = plan.title or (next(value for value in named.groups() if value) if named else None)
        if title:
            trace.append("Looked up the requested seed in the catalog.")
            track_id = _resolve_title(repository, title.strip(' "“”')).track_id
            beats = None
        if plan.pivot is not None:
            pivot = _hit(prior_hits, plan.pivot)
            track_id, beats = pivot.track.track_id, pivot.evidence.match
        if track_id is None:
            raise ValueError("Select a seed track or enter its title.")
        if plan.beats is not None:
            beats = BeatRange(start=plan.beats[0], end=plan.beats[1])
        excluded = query.excluded_artists if query else ()
        if plan.exclude is not None:
            excluded = tuple(
                dict.fromkeys((*excluded, _hit(prior_hits, plan.exclude).track.artist))
            )
        different_artist = plan.different_artist
        if different_artist is None:
            different_artist = previous.different_artist if previous else False
        query = PassageQuery(
            track_id=track_id,
            beats=beats,
            focus=plan.focus or (query.focus if query else "melody"),
            different_harmony=(
                plan.contrast
                if plan.contrast is not None
                else bool(query and query.different_harmony)
            ),
            excluded_artists=excluded,
        )
        hits = tuple(search(query, different_artist))
        message = (
            f"Found {len(hits)} matching tracks." if hits else "No passages meet these controls."
        )
        return TurnOutcome(
            DiscoveryState(query, hits, different_artist),
            "ok",
            explain_hit(explained) if explained else message,
            explained,
            tuple(trace),
            tokens,
            calls,
        )
    except PassageIndexUnavailable:
        raise
    except (KeyError, ValueError) as error:
        return TurnOutcome(
            previous, "clarify", str(error.args[0]), None, tuple(trace), tokens, calls
        )

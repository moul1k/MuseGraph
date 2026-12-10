"""Bounded, deterministic planning for passage-search conversations."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from musegraph.catalog.passages import PassageIndexUnavailable, PassageQuery, PassageRepository
from musegraph.retrieval.passages import BeatRange, PassageHit

HELP = (
    'Try "same melody but different harmony", "beats 0-8", '
    '"exclude the first artist", "more like result 2", or "why result 2?".'
)
SELECT_SEED = "Select a seed track first."
_ORDINALS = {"first": 1, "second": 2, "third": 3}
_REFERENCE = r"(?:result\s+([1-9][0-9]?)|(first|second|third)\s+result)"
_RANGE = re.compile(r"beats?\s+(\d+(?:\.\d+)?)\s*[-\u2013]\s*(\d+(?:\.\d+)?)")


@dataclass(frozen=True, slots=True)
class DiscoveryState:
    """Stable intent and the ordered results the user last saw."""

    query: PassageQuery
    hits: tuple[PassageHit, ...] = ()
    different_artist: bool = False


class DiscoveryTurn(BaseModel):
    """One follow-up with an optional explicit selection from the UI."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=600)
    track_id: str | None = Field(default=None, min_length=1, max_length=128)
    session_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class DiscoveryReply(BaseModel):
    """User-visible tool evidence and preserved search state."""

    session_id: str
    status: str
    message: str
    query: PassageQuery | None
    results: tuple[PassageHit, ...]
    explained: PassageHit | None = None
    trace: tuple[str, ...] = ()
    different_artist: bool = False


@dataclass(frozen=True, slots=True)
class TurnOutcome:
    state: DiscoveryState | None
    status: str
    message: str
    explained: PassageHit | None = None
    trace: tuple[str, ...] = ()
    model_tokens: int = 0
    retrieval_calls: int = 0
    needs_planning: bool = False


def _result(hits: tuple[PassageHit, ...], number: int) -> PassageHit:
    if not 1 <= number <= len(hits):
        raise ValueError(f"Result {number} is not in the previous list.")
    return hits[number - 1]


def _referenced(hits: tuple[PassageHit, ...], match: re.Match[str]) -> PassageHit:
    number, ordinal = match.groups()
    return _result(hits, int(number) if number else _ORDINALS[ordinal])


def explain_hit(hit: PassageHit) -> str:
    """Describe the evidence returned by the retriever."""
    evidence = hit.evidence
    message = (
        f"{hit.track.title}, beats {evidence.match.start:g} to {evidence.match.end:g}, "
        f"matches {evidence.matched_intervals} of {evidence.query_intervals} query intervals."
    )
    if evidence.transposition_semitones is not None:
        message += (
            f" The aligned intervals shift by {evidence.transposition_semitones:+d} semitones."
        )
    if hit.harmony is not None:
        message += f" Estimated chord-sequence similarity is {hit.harmony:.0%}."
    return message


def run_turn(
    repository: PassageRepository,
    turn: DiscoveryTurn,
    previous: DiscoveryState | None,
    *,
    retrieve: Callable[[PassageQuery], list[PassageHit]] | None = None,
) -> TurnOutcome:
    """Resolve references against the previous list and execute at most one search."""
    query = previous.query if previous else None
    hits = previous.hits if previous else ()
    if turn.track_id and (query is None or turn.track_id != query.track_id):
        query = PassageQuery(
            track_id=turn.track_id,
            focus=query.focus if query else "melody",
            different_harmony=query.different_harmony if query else False,
            excluded_artists=query.excluded_artists if query else (),
        )
    command = " ".join(turn.message.lower().replace("\u2019", "'").split()).rstrip(".?!")
    clauses = re.split(r"[,;]\s*(?:(?:and|but)\s+)?|\s+(?:but|and)\s+", command)
    changed = query != (previous.query if previous else None)
    explained: PassageHit | None = None
    calls = 0

    try:
        for clause in map(str.strip, clauses):
            if clause in {"keep that constraint", "keep the constraints", "keep that"}:
                continue
            if query is None:
                return TurnOutcome(previous, "clarify", SELECT_SEED, needs_planning=True)
            if clause in {"find similar passages", "find passages", "search", "try again"}:
                changed = True
            elif clause == "find another piece with this phrase's melody":
                query = query.model_copy(update={"focus": "melody"})
                changed = True
            elif focus := re.fullmatch(r"(?:same|keep the|match) (melody|harmony|rhythm)", clause):
                query = query.model_copy(update={"focus": focus[1]})
                changed = True
            elif clause in {"different harmony", "change the harmony"}:
                query = query.model_copy(update={"different_harmony": True, "focus": "melody"})
                changed = True
            elif clause == "allow similar harmony":
                query = query.model_copy(update={"different_harmony": False})
                changed = True
            elif span := _RANGE.fullmatch(clause):
                beat_range = BeatRange(start=float(span[1]), end=float(span[2]))
                query = query.model_copy(update={"beats": beat_range})
                changed = True
            elif seed := re.fullmatch(rf"more like {_REFERENCE}", clause):
                hit = _referenced(hits, seed)
                query = query.model_copy(
                    update={
                        "track_id": hit.track.track_id,
                        "beats": hit.evidence.match,
                    }
                )
                changed = True
            elif exclusion := re.fullmatch(r"exclude (?:the )?(first|second|third) artist", clause):
                hit = _result(hits, _ORDINALS[exclusion[1]])
                artists = (*query.excluded_artists, hit.track.artist)
                query = PassageQuery.model_validate(
                    {
                        **query.model_dump(),
                        "excluded_artists": tuple(dict.fromkeys(artists)),
                    }
                )
                changed = True
            elif why := re.fullmatch(
                rf"(?:why|explain|show me why) {_REFERENCE}(?: matches)?", clause
            ):
                explained = _referenced(hits, why)
            else:
                return TurnOutcome(previous, "clarify", HELP, needs_planning=True)
        if changed and query is not None:
            calls = 1
            hits = tuple((retrieve or repository.retrieve)(query))
    except KeyError as error:
        return TurnOutcome(previous, "clarify", str(error.args[0]), retrieval_calls=calls)
    except PassageIndexUnavailable:
        raise
    except ValueError as error:
        return TurnOutcome(previous, "clarify", str(error), retrieval_calls=calls)

    if query is None or (not changed and explained is None):
        return TurnOutcome(previous, "clarify", HELP, needs_planning=True)
    state = (
        DiscoveryState(query, hits, previous.different_artist if previous else False)
        if changed
        else previous
    )
    message = f"Found {len(hits)} matching tracks." if hits else "No passages meet these controls."
    return TurnOutcome(
        state,
        "ok",
        explain_hit(explained) if explained else message,
        explained,
        retrieval_calls=int(changed),
    )

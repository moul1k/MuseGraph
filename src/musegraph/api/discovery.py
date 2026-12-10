"""Passage and conversational routes for a local FastAPI instance."""

from collections import OrderedDict
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from musegraph.agents.discovery import DiscoveryReply, DiscoveryState, DiscoveryTurn, run_turn
from musegraph.agents.planner import Planner, PlannerUnavailable
from musegraph.agents.workflow import run_agent
from musegraph.catalog.passages import PassageIndexUnavailable, PassageQuery, PassageRepository
from musegraph.retrieval.passages import PassageHit


def discovery_router(repository: PassageRepository, planner: Planner | None = None) -> APIRouter:
    """Mount a bounded, process-local session store."""
    router = APIRouter()
    sessions: OrderedDict[str, DiscoveryState | None] = OrderedDict()
    lock = Lock()

    @router.post("/passages/search")
    def search(query: PassageQuery) -> list[PassageHit]:
        try:
            return repository.retrieve(query)
        except (FileNotFoundError, PassageIndexUnavailable) as error:
            raise HTTPException(status_code=503, detail="Passage catalog unavailable.") from error
        except KeyError as error:
            raise HTTPException(status_code=404, detail=error.args[0]) from error
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @router.post("/discovery/turn")
    def discover(turn: DiscoveryTurn) -> DiscoveryReply:
        session_id = turn.session_id or uuid4().hex
        with lock:
            if turn.session_id and session_id not in sessions:
                raise HTTPException(status_code=404, detail="Session expired. Start a new search.")
            previous = sessions.get(session_id)
        try:
            outcome = (
                run_agent(repository, turn, previous, planner)
                if planner
                else run_turn(repository, turn, previous)
            )
        except PlannerUnavailable as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except (FileNotFoundError, PassageIndexUnavailable) as error:
            raise HTTPException(status_code=503, detail="Passage catalog unavailable.") from error
        state = outcome.state
        with lock:
            if turn.session_id and (
                session_id not in sessions or sessions[session_id] is not previous
            ):
                raise HTTPException(status_code=409, detail="Session changed. Retry the turn.")
            sessions[session_id] = state
            sessions.move_to_end(session_id)
            if len(sessions) > 256:
                sessions.popitem(last=False)
        return DiscoveryReply(
            session_id=session_id,
            status=outcome.status,
            message=outcome.message,
            query=state.query if state else None,
            results=state.hits if state else (),
            explained=outcome.explained,
            trace=outcome.trace,
            different_artist=state.different_artist if state else False,
        )

    return router

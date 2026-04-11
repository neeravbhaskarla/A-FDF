"""Event stream route."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from gateway.models import EventEnvelope, EventsResponse

router = APIRouter(prefix="/tasks", tags=["events"])


@router.get(
    "/{task_id}/events",
    response_model=EventsResponse,
    summary="Get the event stream for a task",
)
def get_events(
    task_id: str,
    request: Request,
    since_seq: int = Query(0, ge=0, description="Return events with seq >= this value"),
    limit: int = Query(500, ge=1, le=5000, description="Max events to return"),
) -> EventsResponse:
    rec = request.app.state.store.get(task_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    envelopes = rec.events.to_envelopes()
    filtered = [e for e in envelopes if e["seq"] >= since_seq][:limit]
    next_seq = (filtered[-1]["seq"] + 1) if filtered else since_seq
    return EventsResponse(
        task_id=task_id,
        events=[EventEnvelope(**e) for e in filtered],
        next_seq=next_seq,
    )

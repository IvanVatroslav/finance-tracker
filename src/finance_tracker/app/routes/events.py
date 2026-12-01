"""Putovanja i projekti: date ranges with the transactions ticked into them."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_stores

router = APIRouter()


class EventBody(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    date_from: date
    date_to: date


def _event_body(body: EventBody) -> EventBody:
    days = (body.date_to - body.date_from).days
    if days < 0 or days > 366:
        raise HTTPException(status_code=422, detail="range must be 1 to 367 days, from before to")
    return body.model_copy(update={"name": body.name.strip() or "Putovanje"})


@router.get("/api/events")
def events(identity: Caller = Depends(caller)) -> list[dict]:
    """Putovanja i projekti, newest first, each with its total."""
    return get_stores().events.events(identity.user_id)


@router.get("/api/events/{event_id}")
def event(event_id: str, identity: Caller = Depends(caller)) -> dict:
    got = get_stores().events.event(identity.user_id, event_id)
    if got is None:
        raise HTTPException(status_code=404, detail="no such event")
    return got


@router.post("/api/events")
def add_event(body: EventBody, identity: Caller = Depends(caller)) -> dict:
    checked_event = _event_body(body)
    stores = get_stores()
    if len(stores.events.events(identity.user_id)) >= 100:
        raise HTTPException(status_code=409, detail="at most 100 events")
    return {
        "event_id": stores.events.add_event(
            identity.user_id, checked_event.name, checked_event.date_from, checked_event.date_to
        )
    }


@router.put("/api/events/{event_id}")
def update_event(event_id: str, body: EventBody, identity: Caller = Depends(caller)) -> dict:
    checked_event = _event_body(body)
    if not get_stores().events.update_event(
        identity.user_id,
        event_id,
        checked_event.name,
        checked_event.date_from,
        checked_event.date_to,
    ):
        raise HTTPException(status_code=404, detail="no such event")
    return {"event_id": event_id}


@router.delete("/api/events/{event_id}")
def delete_event(event_id: str, identity: Caller = Depends(caller)) -> dict:
    if not get_stores().events.delete_event(identity.user_id, event_id):
        raise HTTPException(status_code=404, detail="no such event")
    return {"event_id": event_id, "deleted": True}


class EventMarkBody(BaseModel):
    included: bool


@router.put("/api/events/{event_id}/transactions/{transaction_id}")
def mark_event(
    event_id: str, transaction_id: str, body: EventMarkBody, identity: Caller = Depends(caller)
) -> dict:
    """Tick or untick a transaction; one from outside the range can be ticked in (a flight)."""
    if not get_stores().events.mark_event(
        identity.user_id, event_id, transaction_id, body.included
    ):
        raise HTTPException(status_code=404, detail="no such event or transaction")
    return {"event_id": event_id, "transaction_id": transaction_id, "included": body.included}

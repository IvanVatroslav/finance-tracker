"""Keks credits settled against the bill they paid back."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_stores
from finance_tracker.clock import today_in_zagreb

router = APIRouter()


@router.get("/api/settlements")
def settlements(identity: Caller = Depends(caller)) -> list[dict]:
    """Keks credits grouped under the bill each most likely paid back, waiting for a yes or no."""
    return get_stores().settlements.settlements(identity.user_id, today_in_zagreb())


class SettleBody(BaseModel):
    bill_transaction_id: str | None = Field(default=None, max_length=200)
    credit_ids: list[str] = Field(min_length=1, max_length=50)


@router.post("/api/settlements")
def settle(body: SettleBody, identity: Caller = Depends(caller)) -> list[dict]:
    """Yes (bill id): the credits net against that bill. No (null): they stay in Osobe."""
    stores = get_stores()
    if not stores.settlements.settle(identity.user_id, body.bill_transaction_id, body.credit_ids):
        raise HTTPException(status_code=404, detail="no such bill or Keks credit")
    return stores.settlements.settlements(identity.user_id, today_in_zagreb())

"""The transaction list, manual entries, and per-transaction category and one-off marks."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_stores, parse_month
from finance_tracker.app.store.analysis import TransactionFilter
from finance_tracker.app.store.manual import ManualEntry

router = APIRouter()


class ManualTransactionBody(BaseModel):
    booking_date: date
    amount: float = Field(gt=-1_000_000, lt=1_000_000, description="signed, negative = spend")
    name: str = Field(min_length=1, max_length=80)
    note: str | None = Field(default=None, max_length=200)
    category_id: str | None = Field(default=None, max_length=40)


@router.post("/api/transactions")
def add_transaction(body: ManualTransactionBody, identity: Caller = Depends(caller)) -> dict:
    """Cash and anything the bank never sees, entered by hand."""
    stores = get_stores()
    if body.amount == 0:
        raise HTTPException(status_code=422, detail="amount must not be zero")
    if body.category_id and body.category_id not in {
        category["category_id"] for category in stores.categories.categories(identity.user_id)
    }:
        raise HTTPException(status_code=422, detail="unknown category")
    return stores.manual.add_manual_transaction(
        identity.user_id,
        ManualEntry(
            booking_date=body.booking_date,
            amount=body.amount,
            name=body.name,
            note=body.note,
            category_id=body.category_id,
        ),
    )


@router.delete("/api/transactions/{transaction_id}")
def delete_transaction(transaction_id: str, identity: Caller = Depends(caller)) -> dict:
    """Only manual entries can be deleted, and only by their owner."""
    if not get_stores().manual.delete_manual_transaction(identity.user_id, transaction_id):
        raise HTTPException(status_code=404, detail="not a manual entry of yours")
    return {"transaction_id": transaction_id, "deleted": True}


@router.get("/api/transactions")
def transactions(
    month: str | None = None,
    category: str | None = None,
    merchant: str | None = None,
    q: str | None = Query(None, max_length=80),
    uncategorized: bool = False,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    identity: Caller = Depends(caller),
) -> list[dict]:
    return get_stores().reads.transactions(
        identity.user_id,
        TransactionFilter(
            month=parse_month(month),
            category_id=category,
            merchant_key=merchant,
            search=q,
            uncategorized=uncategorized,
            limit=limit,
            offset=offset,
        ),
    )


class OverrideBody(BaseModel):
    category_id: str = Field(min_length=1, max_length=40)
    note: str | None = Field(default=None, max_length=200)


@router.post("/api/transactions/{transaction_id}/category")
def set_category(
    transaction_id: str, body: OverrideBody, identity: Caller = Depends(caller)
) -> dict:
    stores = get_stores()
    if body.category_id not in {
        category["category_id"] for category in stores.categories.categories(identity.user_id)
    }:
        raise HTTPException(status_code=422, detail="unknown category")
    stores.overrides.set_override(identity.user_id, transaction_id, body.category_id, body.note)
    return {"transaction_id": transaction_id, "category_id": body.category_id}


class OneOffBody(BaseModel):
    is_one_off: bool


@router.put("/api/transactions/{transaction_id}/one-off")
def set_one_off(transaction_id: str, body: OneOffBody, identity: Caller = Depends(caller)) -> dict:
    """A one-off ("jednokratni trošak") is in the totals, not in averages and comparisons."""
    if not get_stores().overrides.set_one_off(identity.user_id, transaction_id, body.is_one_off):
        raise HTTPException(status_code=404, detail="unknown spending transaction")
    return {"transaction_id": transaction_id, "is_one_off": body.is_one_off}


@router.delete("/api/transactions/{transaction_id}/category")
def clear_category(transaction_id: str, identity: Caller = Depends(caller)) -> dict:
    """Undo a manual category on one transaction (same trust model as setting it)."""
    get_stores().overrides.clear_override(identity.user_id, transaction_id)
    return {"transaction_id": transaction_id, "cleared": True}

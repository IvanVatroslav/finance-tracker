"""The caller's categories and the merchant-wide category rule."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_stores
from finance_tracker.app.store.analysis import TransactionFilter

router = APIRouter()


@router.get("/api/categories")
def categories(identity: Caller = Depends(caller)) -> list[dict]:
    return get_stores().categories.categories(identity.user_id)


class CategoryBody(BaseModel):
    name: str = Field(min_length=2, max_length=40)


@router.post("/api/categories")
def add_category(body: CategoryBody, identity: Caller = Depends(caller)) -> dict:
    """A category of the caller's own; plain spending, never a transfer or income."""
    return get_stores().categories.add_category(identity.user_id, body.name)


class MerchantCategoryBody(BaseModel):
    merchant_key: str = Field(min_length=1, max_length=200)
    category_id: str = Field(min_length=1, max_length=40)


@router.post("/api/merchants/category")
def set_merchant_category(body: MerchantCategoryBody, identity: Caller = Depends(caller)) -> dict:
    """Apply a category to every transaction of a merchant (UX review item 7). The merchant
    table is shared across users by design (SPEC section 5): a merchant key names a business,
    not a person's data, and the caller must already see that key in their own transactions."""
    stores = get_stores()
    if body.category_id not in {
        category["category_id"] for category in stores.categories.categories(identity.user_id)
    }:
        raise HTTPException(status_code=422, detail="unknown category")
    if not stores.reads.transactions(
        identity.user_id, TransactionFilter(merchant_key=body.merchant_key, limit=1)
    ):
        raise HTTPException(status_code=404, detail="unknown merchant")
    stores.overrides.set_merchant_category(identity.user_id, body.merchant_key, body.category_id)
    return {"merchant_key": body.merchant_key, "category_id": body.category_id}


@router.delete("/api/merchants/category")
def clear_merchant_category(
    merchant_key: str = Query(...), identity: Caller = Depends(caller)
) -> dict:
    """Undo 'apply to all from this merchant'."""
    stores = get_stores()
    if not stores.reads.transactions(
        identity.user_id, TransactionFilter(merchant_key=merchant_key, limit=1)
    ):
        raise HTTPException(status_code=404, detail="unknown merchant")
    stores.overrides.clear_merchant_category(identity.user_id, merchant_key)
    return {"merchant_key": merchant_key, "cleared": True}

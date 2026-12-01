"""Read-only views over the marts: months, balances, Analiza, signals, subscriptions."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_stores, parse_month
from finance_tracker.app.store.analysis import AnalysisRequest
from finance_tracker.clock import today_in_zagreb

router = APIRouter()


@router.get("/api/summary")
def summary(months: int = Query(13, ge=1, le=60), identity: Caller = Depends(caller)) -> list[dict]:
    return get_stores().reads.summary(identity.user_id, months)


@router.get("/api/months/{month}/pace")
def month_pace(month: str, identity: Caller = Depends(caller)) -> dict:
    return get_stores().reads.pace(identity.user_id, parse_month(month), today_in_zagreb())


@router.get("/api/bootstrap")
def bootstrap(month: str | None = None, identity: Caller = Depends(caller)) -> dict:
    """One round trip for the app start: session lists plus the selected month (default: today's)."""
    today = today_in_zagreb()
    return get_stores().bootstrap(
        identity.user_id, parse_month(month) or today.replace(day=1), today
    )


@router.get("/api/months/{month}/bundle")
def month_bundle(month: str, identity: Caller = Depends(caller)) -> dict:
    """Prefetch of one month: pace, categories, merchants, transactions."""
    return get_stores().bundle(identity.user_id, parse_month(month), today_in_zagreb())


@router.get("/api/balances")
def balances(identity: Caller = Depends(caller)) -> dict:
    """Money on the accounts now and at each month end (walked back from the latest balance)."""
    return get_stores().reads.balance_history(identity.user_id)


@router.get("/api/balances/series")
def balance_series(
    date_from: str = Query(..., alias="from"),
    date_to: str = Query(..., alias="to"),
    identity: Caller = Depends(caller),
) -> dict:
    """Balance per day over a span, for the Analiza "Stanje" measure."""
    try:
        start, end = date.fromisoformat(date_from), date.fromisoformat(date_to)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="from/to must be YYYY-MM-DD") from exc
    if end < start or (end - start).days > 1100:
        raise HTTPException(status_code=422, detail="range must be 1 day to 3 years")
    return get_stores().reads.balance_series(identity.user_id, start, end)


@router.get("/api/analysis")
def analysis(
    date_from: str = Query(..., alias="from"),
    date_to: str = Query(..., alias="to"),
    granularity: str = Query("month", pattern="^(day|week|month)$"),
    group_by: str = Query("category", pattern="^(category|merchant|account)$"),
    top: int = Query(8, ge=1, le=20),
    identity: Caller = Depends(caller),
) -> dict:
    try:
        start, end = date.fromisoformat(date_from), date.fromisoformat(date_to)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="from/to must be YYYY-MM-DD") from exc
    if end < start or (end - start).days > 1100:
        raise HTTPException(status_code=422, detail="range must be 1 day to 3 years")
    return get_stores().reads.analysis(
        identity.user_id,
        AnalysisRequest(
            date_from=start, date_to=end, granularity=granularity, group_by=group_by, top=top
        ),
    )


@router.get("/api/months/{month}/categories")
def month_categories(month: str, identity: Caller = Depends(caller)) -> list[dict]:
    return get_stores().reads.categories_for_month(
        identity.user_id, parse_month(month), today_in_zagreb()
    )


@router.get("/api/months/{month}/merchants")
def month_merchants(
    month: str, limit: int = Query(20, ge=1, le=200), identity: Caller = Depends(caller)
) -> list[dict]:
    return get_stores().reads.merchants_for_month(identity.user_id, parse_month(month), limit)


@router.get("/api/categories/{category_id}/history")
def category_history(
    category_id: str, months: int = Query(13, ge=1, le=60), identity: Caller = Depends(caller)
) -> list[dict]:
    return get_stores().reads.category_history(identity.user_id, category_id, months)


@router.get("/api/recurring")
def recurring(identity: Caller = Depends(caller)) -> list[dict]:
    return get_stores().reads.recurring(identity.user_id)


@router.get("/api/anomalies")
def anomalies(identity: Caller = Depends(caller)) -> list[dict]:
    return get_stores().reads.anomalies(identity.user_id)


class DismissBody(BaseModel):
    kind: str = Field(
        pattern="^(transaction|category|price_change|new_merchant|big_day|duplicate)$"
    )
    ref: str = Field(min_length=1, max_length=120)
    dismissed: bool = True


@router.post("/api/anomalies/dismiss")
def dismiss_anomaly(body: DismissBody, identity: Caller = Depends(caller)) -> dict:
    """ "Riješeno" on Neobično: hide one signal (kind + ref as the API returned it); false undoes."""
    get_stores().reads.dismiss_signal(identity.user_id, body.kind, body.ref, body.dismissed)
    return {"kind": body.kind, "ref": body.ref, "dismissed": body.dismissed}


@router.get("/api/subscriptions")
def subscriptions(identity: Caller = Depends(caller)) -> dict:
    """Neobično's Pretplate section: active plans with the yearly cost and next charge, ended ones,
    and the recurring charges that are no plan."""
    return get_stores().reads.subscriptions(identity.user_id, today_in_zagreb())

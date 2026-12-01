"""Trading 212 connect/disconnect, the portfolio, and Stanje snapshots."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_settings, get_stores
from finance_tracker.cloud_run import start_job

log = logging.getLogger("app")

router = APIRouter()


class BrokerConnectBody(BaseModel):
    api_key: str = Field(min_length=8, max_length=400)
    # Trading 212 shows the secret once, at generation; older keys have none
    api_secret: str | None = Field(default=None, max_length=400)


@router.post("/api/broker/connect")
def broker_connect(body: BrokerConnectBody, identity: Caller = Depends(caller)) -> dict:
    """The user's own Trading 212 key, straight into their own secret. The app can add a version
    but never read one back, so the key is write-only from here (finance_tracker.brokers)."""
    import httpx

    from finance_tracker import brokers
    from finance_tracker.adapters.trading212 import Trading212Client

    key = body.api_key.strip()
    secret = (body.api_secret or "").strip() or None
    # ask the broker once: a key that does not work must not be stored (and the user hears it now)
    try:
        Trading212Client(key, secret).summary()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403):
            raise HTTPException(status_code=422, detail="Trading 212 nije prihvatio ključ") from exc
        raise HTTPException(status_code=502, detail="Trading 212 ne odgovara") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Trading 212 ne odgovara") from exc

    settings = get_settings()
    stores = get_stores()
    brokers.store_key(settings.project, settings.region, identity.user_id, key, secret)
    brokers.connect(stores.core.bq, settings.project, identity.user_id)
    stores.core.cache.clear()
    _start_broker_job(identity.user_id)
    return {"connected": True}


@router.delete("/api/broker/connect")
def broker_disconnect(identity: Caller = Depends(caller)) -> dict:
    """Disconnect: the stored key is destroyed; the snapshots already taken stay."""
    from finance_tracker import brokers

    settings = get_settings()
    stores = get_stores()
    brokers.disconnect(stores.core.bq, settings.project, identity.user_id)
    brokers.forget_key(settings.project, identity.user_id)
    stores.core.cache.clear()
    return {"connected": False}


def _start_broker_job(user_id: str) -> None:
    """First snapshot right after connecting, so the screen has numbers within a minute."""
    settings = get_settings()
    try:
        start_job(settings.project, settings.region, "broker", {"FT_BROKER_USER": user_id})
    except Exception:
        log.exception("could not start the broker job; the daily run will pick it up")


@router.get("/api/investments")
def investments(identity: Caller = Depends(caller)) -> dict:
    """The broker's latest snapshot; {"connected": false} when there is none."""
    from finance_tracker import brokers

    stores = get_stores()
    is_connected = identity.user_id in brokers.connected_users(stores.core.bq, stores.core.project)
    data = stores.investments.investments(identity.user_id)
    return {"connected": is_connected, "has_data": bool(data), **(data or {})}


@router.get("/api/snapshots")
def snapshots(
    granularity: str = Query("all", pattern="^(all|day|week|month)$"),
    identity: Caller = Depends(caller),
) -> list[dict]:
    """Analiza > Stanje: bank pulls with the broker next to them, newest first."""
    from finance_tracker.snapshots import by_granularity

    return list(
        reversed(by_granularity(get_stores().investments.snapshots(identity.user_id), granularity))
    )


@router.get("/api/snapshots/diff")
def snapshot_diff(a: str, b: str, identity: Caller = Depends(caller)) -> dict:
    got = get_stores().investments.snapshot_diff(identity.user_id, a, b)
    if got is None:
        raise HTTPException(status_code=404, detail="no such snapshot")
    return got

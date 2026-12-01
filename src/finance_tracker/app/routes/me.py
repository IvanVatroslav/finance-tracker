"""The caller's own account: who am I, export everything, erase everything (GDPR)."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_settings, get_stores
from finance_tracker.cloud_run import start_job

log = logging.getLogger("app")

router = APIRouter()


@router.get("/api/me")
def me(identity: Caller = Depends(caller)) -> dict:
    """Also the onboarding hook: the first call for a new Google account creates its user row."""
    get_stores().accounts.ensure_user(identity.user_id)
    return {"email": identity.email, "user_id": identity.user_id}


@router.get("/api/me/export")
def export_me(identity: Caller = Depends(caller)) -> Response:
    """Everything stored about the caller, as a JSON download (GDPR art. 15)."""
    from finance_tracker.app.erase import export

    stores = get_stores()
    data = export(stores.core.bq, stores.core.project, identity.user_id)
    return Response(
        content=json.dumps(
            {"email": identity.email, "user_id": identity.user_id, **data}, ensure_ascii=False
        ),
        media_type="application/json",
        headers={"content-disposition": 'attachment; filename="financier-podaci.json"'},
    )


class EraseBody(BaseModel):
    confirm_email: str = Field(min_length=3, max_length=200)


@router.delete("/api/me")
def erase_me(body: EraseBody, identity: Caller = Depends(caller)) -> dict:
    """Delete every row and object of the caller (GDPR art. 17), through the erase job (the app is
    read-only on staging and the marts). The typed e-mail must match the signed-in account; signing
    in afterwards starts an empty account."""
    if body.confirm_email.strip().lower() != identity.email.lower():
        raise HTTPException(status_code=422, detail="e-mail se ne poklapa s prijavljenim računom")
    settings = get_settings()
    execution = start_job(
        settings.project, settings.region, "erase", {"FT_ERASE_USER": identity.user_id}
    )
    stores = get_stores()
    stores.snapshots.invalidate(identity.user_id)
    stores.accounts.forget_user(identity.user_id)
    log.info("erase started for one user")
    return {"execution": execution}

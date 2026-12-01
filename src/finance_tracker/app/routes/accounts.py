"""Bank accounts, user settings, sync now, and the Enable Banking consent flow."""

from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from finance_tracker.app.auth import Caller
from finance_tracker.app.deps import caller, get_settings, get_stores
from finance_tracker.cloud_run import start_job

log = logging.getLogger("app")
CONSENT_DAYS = 179  # PBZ and Revolut allow 180 exactly (SPEC section 13)

router = APIRouter()


@router.get("/api/accounts")
def accounts(identity: Caller = Depends(caller)) -> list[dict]:
    return get_stores().accounts.accounts(identity.user_id)


class AccountBody(BaseModel):
    nickname: str | None = Field(default=None, max_length=40)
    hidden: bool = False


@router.put("/api/accounts/{account_id}")
def set_account(
    body: AccountBody, account_id: str, identity: Caller = Depends(caller)
) -> list[dict]:
    """Rename an account or hide it. A hidden account is not listed and its balance is left out
    of the total; its transactions keep counting."""
    name = (body.nickname or "").strip() or None
    if not get_stores().accounts.set_account(identity.user_id, account_id, name, body.hidden):
        raise HTTPException(status_code=404, detail="no such account")
    return get_stores().accounts.accounts(identity.user_id)


class SettingsBody(BaseModel):
    recap_rule: str = Field(pattern="^(first|first_workday|day)$")
    recap_day: int = Field(default=1, ge=1, le=28)
    recap_hour: int = Field(default=7)


@router.get("/api/settings")
def user_settings(identity: Caller = Depends(caller)) -> dict:
    return get_stores().accounts.user_settings(identity.user_id)


@router.put("/api/settings")
def set_user_settings(body: SettingsBody, identity: Caller = Depends(caller)) -> dict:
    """When the monthly recap lands: the 1st, the first working day, or a day of the month."""
    from finance_tracker.recap.schedule import SLOT_HOURS

    if body.recap_hour not in SLOT_HOURS:
        raise HTTPException(status_code=422, detail=f"recap_hour must be one of {SLOT_HOURS}")
    get_stores().accounts.set_user_settings(
        identity.user_id, body.recap_rule, body.recap_day, body.recap_hour
    )
    return get_stores().accounts.user_settings(identity.user_id)


@router.post("/api/sync")
def sync_now(identity: Caller = Depends(caller)) -> dict:
    """Run the ingest job now (it triggers transform when done). Needs run.invoker on the job
    for the app's service account."""
    settings = get_settings()
    execution = start_job(settings.project, settings.region, "ingest")
    get_stores().snapshots.invalidate(identity.user_id)
    return {"execution": execution}


# state -> (expiry, user_id): the callback registers the accounts to the user who started the
# flow; every new state purges the expired ones, so abandoned flows do not pile up
STATE_TTL = timedelta(minutes=15)
_pending_states: dict[str, tuple[datetime, str]] = {}


def _remember_state(state: str, user_id: str, now: datetime) -> None:
    for expired in [k for k, (expiry, _) in _pending_states.items() if expiry < now]:
        del _pending_states[expired]
    _pending_states[state] = (now + STATE_TTL, user_id)


def _eb_client():
    from finance_tracker.adapters.enable_banking import EnableBankingClient

    settings = get_settings()
    return EnableBankingClient(settings.eb_application_id, settings.eb_private_key)


@router.get("/api/banks")
def banks(identity: Caller = Depends(caller)) -> list[dict]:
    """The banks the app can connect, for Postavke."""
    from finance_tracker.adapters.enable_banking import BANKS

    return [{"bank_id": bank.bank_id, "name": bank.aspsp_name} for bank in BANKS.values()]


@router.get("/api/consent/start")
def consent_start(bank: str = Query(...), identity: Caller = Depends(caller)) -> dict:
    """Returns the authorization URL of the chosen bank; the app opens it in the same tab."""
    from finance_tracker.adapters.enable_banking import BANKS

    if bank not in BANKS:
        raise HTTPException(status_code=404, detail="unknown bank")
    redirect_url = get_settings().consent_redirect_url
    state = secrets.token_urlsafe(24)
    _remember_state(state, identity.user_id, datetime.now(UTC))
    url = _eb_client().start_auth(
        aspsp=BANKS[bank].aspsp,
        redirect_url=redirect_url,
        state=state,
        valid_until=datetime.now(UTC) + timedelta(days=CONSENT_DAYS),
    )
    return {"url": url}


def _start_first_pull(settings) -> bool:
    """Run ingest right after a consent: many banks give the full history only for about an hour
    after the authorisation, then 90 days (Enable Banking FAQ). False when the job did not start;
    the accounts are linked either way and the 06:00 run pulls what the bank still gives."""
    from google.api_core.exceptions import GoogleAPIError

    try:
        start_job(settings.project, settings.region, "ingest")
    except GoogleAPIError:
        log.exception("ingest did not start after the consent")
        return False
    return True


@router.get("/callback", name="consent_callback")
def consent_callback(code: str = Query(...), state: str = Query(...)) -> RedirectResponse:
    """Enable Banking redirects here; behind IAP only the signed-in owner can reach it."""
    pending = _pending_states.pop(state, None)
    if pending is None or pending[0] < datetime.now(UTC):
        raise HTTPException(status_code=400, detail="unknown or expired state")
    user_id = pending[1]
    from google.cloud import bigquery

    from finance_tracker.accounts import register_session, skipped_currencies

    settings = get_settings()
    session = _eb_client().create_session(code)
    linked = register_session(
        bigquery.Client(project=settings.project, location=settings.bq_location),
        settings.project,
        session,
        user_id,
    )
    skipped = skipped_currencies(session)
    get_stores().snapshots.invalidate()
    log.info(
        "consent for %s: %d account(s) linked, %d skipped for their currency %s",
        session["aspsp"]["name"],
        len(linked),
        len(skipped),
        sorted(set(skipped)),
    )
    is_pulling = bool(linked) and _start_first_pull(settings)
    outcome = "ok" if linked else "none"
    query = f"consent={outcome}&skipped={len(skipped)}&pull={int(is_pulling)}"
    return RedirectResponse(url=f"/settings?{query}", status_code=303)

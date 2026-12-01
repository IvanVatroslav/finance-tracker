"""Signing in and out, plus the public endpoints the sign-in screen needs."""

from __future__ import annotations

import logging
import os

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse

from finance_tracker.app.auth import (
    SESSION_COOKIE,
    SESSION_DAYS,
    login_with_google,
    make_session,
)
from finance_tracker.app.store.core import QueryCache

log = logging.getLogger("app")

router = APIRouter()


# one small PNG per bank, fetched from Enable Banking's brand endpoint (the source the aspsps
# listing points at) and served from here, so the browser never talks to a third party and the
# bank's CDN never sees the user; a day's TTL picks up a new logo, the cap bounds the memory
BRAND_TTL_SECONDS = 24 * 3600
BRAND_MAX_ENTRIES = 200
_BRANDS = QueryCache(ttl=BRAND_TTL_SECONDS, max_entries=BRAND_MAX_ENTRIES)
BRAND_URL = "https://enablebanking.com/brands/{country}/{bank}/"


def _fetch_brand(country: str, bank: str) -> bytes:
    import httpx

    response = httpx.get(
        BRAND_URL.format(country=country, bank=bank), timeout=10, follow_redirects=True
    )
    response.raise_for_status()
    return response.content


@router.get("/api/brand/{bank_id}")
def brand(bank_id: str) -> Response:
    """The logo of a bank the app can connect; the brand URL takes Enable Banking's own spelling
    of the name ("Revolut", not "REVOLUT")."""
    from finance_tracker.adapters.enable_banking import BANKS

    bank = BANKS.get(bank_id.upper())
    if bank is None:
        raise HTTPException(status_code=404, detail="unknown bank")
    try:
        content = _BRANDS.get_or_set(
            bank.bank_id, lambda: _fetch_brand(bank.country, bank.aspsp_name)
        )
    except Exception as exc:
        raise HTTPException(status_code=404, detail="no logo for this bank") from exc
    return Response(
        content=content,
        media_type="image/png",
        headers={"cache-control": "public, max-age=604800"},
    )


@router.get("/api/config")
def config() -> dict:
    """Public: what the sign-in screen needs."""
    return {"google_client_id": os.environ.get("GOOGLE_CLIENT_ID", "")}


def _set_session(response: Response, email: str, request: Request) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        make_session(email),
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        path="/",
    )


@router.post("/api/auth/google")
async def auth_google(request: Request) -> Response:
    """Google Identity Services posts here: JSON {credential} from the popup flow, or a form
    with credential + g_csrf_token from the redirect flow (double-submit cookie check)."""
    ctype = request.headers.get("content-type", "")
    if "application/json" in ctype:
        credential = (await request.json()).get("credential", "")
        should_redirect = False
    else:
        form = await request.form()
        credential = str(form.get("credential", ""))
        csrf_body = str(form.get("g_csrf_token", ""))
        if not csrf_body or csrf_body != request.cookies.get("g_csrf_token"):
            raise HTTPException(status_code=400, detail="csrf check failed")
        should_redirect = True
    email = login_with_google(credential)
    response: Response = (
        RedirectResponse(url="/", status_code=303)
        if should_redirect
        else JSONResponse({"email": email})
    )
    _set_session(response, email, request)
    log.info("signed in: %s", email)
    return response


@router.post("/api/auth/logout")
def logout() -> Response:
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/healthz")
def healthz() -> dict:
    return {"ok": True}

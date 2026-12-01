"""Who is calling.

Production: Google sign-in inside the app (Google Identity Services). The browser posts a
Google ID token to /api/auth/google; we verify it against GOOGLE_CLIENT_ID (public, no
secret involved), check the email allowlist and set a signed session cookie for 30 days.
IAP headers are still honoured if the service is ever put behind IAP again, and DEV_USER_EMAIL
stands in locally. Multi-user: every signed-in Google account gets its own user_id derived
from the lowercased email (user_id_for), and every query is scoped to it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from dataclasses import dataclass

from fastapi import HTTPException, Request

IAP_EMAIL_HEADER = "x-goog-authenticated-user-email"
IAP_JWT_HEADER = "x-goog-iap-jwt-assertion"
SESSION_COOKIE = "ft_session"
SESSION_DAYS = 30


@dataclass(frozen=True)
class Caller:
    email: str
    user_id: str


def user_id_for(email: str) -> str:
    """Stable pseudonymous id for a Google account: "u_" + first 20 hex of sha256(lower(email)).

    Email rather than the Google subject id because it is available on every path (IAP header,
    IAP JWT, in-app sign-in, local dev) and the owner's existing data was migrated to this id.
    """
    return "u_" + hashlib.sha256(email.strip().lower().encode()).hexdigest()[:20]


def allowed_emails() -> set[str]:
    return {
        address.strip().lower()
        for address in os.environ.get("ALLOWED_EMAILS", "").split(",")
        if address.strip()
    }


def _check_allowed(email: str) -> str:
    email = email.strip().lower()
    allowed = allowed_emails()
    if allowed and email not in allowed:
        raise HTTPException(status_code=403, detail="not allowed")
    return email


# ---- session cookie ---------------------------------------------------------------------


def _session_key() -> bytes:
    key = os.environ.get("SESSION_KEY")
    if not key:
        raise HTTPException(status_code=500, detail="SESSION_KEY not configured")
    return key.encode()


def make_session(email: str, days: int = SESSION_DAYS, now: float | None = None) -> str:
    exp = int((now or time.time()) + days * 86400)
    payload = f"{email}|{exp}".encode()
    sig = hmac.new(_session_key(), payload, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(payload).decode() + "." + base64.urlsafe_b64encode(sig).decode()


def parse_session(token: str | None, now: float | None = None) -> str | None:
    """Email from a valid, unexpired session token, else None."""
    if not token or "." not in token:
        return None
    try:
        p64, s64 = token.split(".", 1)
        payload = base64.urlsafe_b64decode(p64)
        sig = base64.urlsafe_b64decode(s64)
    except Exception:  # noqa: BLE001 - any malformed token is simply invalid
        return None
    if not hmac.compare_digest(sig, hmac.new(_session_key(), payload, hashlib.sha256).digest()):
        return None
    email, _, exp = payload.decode().partition("|")
    if not exp.isdigit() or int(exp) < (now or time.time()):
        return None
    return email


# ---- Google ID token --------------------------------------------------------------------


def verify_google_id_token(token: str, client_id: str) -> str:
    """Email from a Google ID token issued for our client id; raises on anything else."""
    from google.auth.transport import requests as ga_requests
    from google.oauth2 import id_token

    claims = id_token.verify_oauth2_token(token, ga_requests.Request(), audience=client_id)
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise ValueError("bad issuer")
    if not claims.get("email_verified"):
        raise ValueError("email not verified")
    return claims["email"]


def login_with_google(credential: str) -> str:
    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    if not client_id:
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID not configured")
    try:
        email = verify_google_id_token(credential, client_id)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="invalid Google token") from exc
    return _check_allowed(email)


# ---- IAP (kept for the case the service goes behind IAP again) --------------------------


def _verify_iap_jwt(token: str, audience: str) -> str:
    from google.auth.transport import requests as ga_requests
    from google.oauth2 import id_token

    claims = id_token.verify_token(
        token,
        ga_requests.Request(),
        audience=audience,
        certs_url="https://www.gstatic.com/iap/verify/public_key",
    )
    return claims["email"]


# ---- resolve ----------------------------------------------------------------------------


def caller_from_request(request: Request) -> Caller:
    """Resolve and authorize the caller or raise 401/403."""
    email: str | None = None

    if os.environ.get("SESSION_KEY"):
        email = parse_session(request.cookies.get(SESSION_COOKIE))

    if email is None and (audience := os.environ.get("IAP_AUDIENCE")):
        token = request.headers.get(IAP_JWT_HEADER)
        if token:
            try:
                email = _verify_iap_jwt(token, audience)
            except Exception as exc:
                raise HTTPException(status_code=401, detail="invalid IAP assertion") from exc

    if email is None and not os.environ.get("IAP_AUDIENCE"):
        header = request.headers.get(IAP_EMAIL_HEADER)
        if header:
            email = header.split(":", 1)[-1]

    if email is None and (dev := os.environ.get("DEV_USER_EMAIL")):
        email = dev

    if email is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    email = _check_allowed(email)
    return Caller(email=email, user_id=user_id_for(email))

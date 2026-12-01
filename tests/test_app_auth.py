import pytest
from fastapi import HTTPException
from starlette.requests import Request

from finance_tracker.app.auth import caller_from_request, user_id_for


def _req(headers: dict[str, str]) -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/me",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "query_string": b"",
    }
    return Request(scope)


def test_iap_header_allowed(monkeypatch):
    monkeypatch.delenv("IAP_AUDIENCE", raising=False)
    monkeypatch.setenv("ALLOWED_EMAILS", "Owner@Example.com")
    c = caller_from_request(
        _req({"X-Goog-Authenticated-User-Email": "accounts.google.com:owner@example.com"})
    )
    assert c.email == "owner@example.com"
    assert c.user_id == user_id_for("Owner@Example.COM")
    assert c.user_id.startswith("u_") and len(c.user_id) == 22


def test_user_id_is_stable_and_case_insensitive():
    assert user_id_for("a@b.c") == user_id_for(" A@B.C ")
    assert user_id_for("a@b.c") != user_id_for("x@b.c")


def test_iap_header_not_allowed(monkeypatch):
    monkeypatch.delenv("IAP_AUDIENCE", raising=False)
    monkeypatch.setenv("ALLOWED_EMAILS", "owner@example.com")
    with pytest.raises(HTTPException) as e:
        caller_from_request(
            _req({"X-Goog-Authenticated-User-Email": "accounts.google.com:intruder@example.com"})
        )
    assert e.value.status_code == 403


def test_no_identity_is_401(monkeypatch):
    monkeypatch.delenv("IAP_AUDIENCE", raising=False)
    monkeypatch.delenv("DEV_USER_EMAIL", raising=False)
    with pytest.raises(HTTPException) as e:
        caller_from_request(_req({}))
    assert e.value.status_code == 401


def test_dev_email_fallback(monkeypatch):
    monkeypatch.delenv("IAP_AUDIENCE", raising=False)
    monkeypatch.setenv("DEV_USER_EMAIL", "dev@example.com")
    monkeypatch.delenv("ALLOWED_EMAILS", raising=False)
    assert caller_from_request(_req({})).email == "dev@example.com"


def test_audience_requires_assertion(monkeypatch):
    monkeypatch.setenv("IAP_AUDIENCE", "/projects/1/locations/x/services/app")
    with pytest.raises(HTTPException) as e:
        caller_from_request(
            _req({"X-Goog-Authenticated-User-Email": "accounts.google.com:owner@example.com"})
        )
    assert e.value.status_code == 401

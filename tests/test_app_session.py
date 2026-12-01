import pytest
from fastapi import HTTPException
from starlette.requests import Request

from finance_tracker.app.auth import (
    SESSION_COOKIE,
    caller_from_request,
    make_session,
    parse_session,
)


def _req(headers: dict[str, str] | None = None, cookies: dict[str, str] | None = None) -> Request:
    hdrs = dict(headers or {})
    if cookies:
        hdrs["cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/me",
        "headers": [(k.lower().encode(), v.encode()) for k, v in hdrs.items()],
        "query_string": b"",
    }
    return Request(scope)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("SESSION_KEY", "test-key-not-secret")
    monkeypatch.delenv("IAP_AUDIENCE", raising=False)
    monkeypatch.delenv("DEV_USER_EMAIL", raising=False)
    monkeypatch.setenv("ALLOWED_EMAILS", "owner@example.com")


def test_session_roundtrip():
    tok = make_session("owner@example.com", now=1_000_000)
    assert parse_session(tok, now=1_000_000 + 10) == "owner@example.com"


def test_session_expired():
    tok = make_session("owner@example.com", days=1, now=1_000_000)
    assert parse_session(tok, now=1_000_000 + 2 * 86400) is None


def test_session_tampered():
    tok = make_session("owner@example.com")
    p, s = tok.split(".")
    flipped = ("A" if p[0] != "A" else "B") + p[1:]
    assert parse_session(flipped + "." + s) is None
    assert parse_session(p + "." + s[:-2] + "AA") is None
    assert parse_session("garbage") is None
    assert parse_session(None) is None


def test_cookie_authenticates():
    c = caller_from_request(_req(cookies={SESSION_COOKIE: make_session("owner@example.com")}))
    assert c.email == "owner@example.com"


def test_cookie_for_unlisted_email_is_403():
    with pytest.raises(HTTPException) as e:
        caller_from_request(_req(cookies={SESSION_COOKIE: make_session("intruder@example.com")}))
    assert e.value.status_code == 403


def test_no_cookie_is_401():
    with pytest.raises(HTTPException) as e:
        caller_from_request(_req())
    assert e.value.status_code == 401


def test_bad_cookie_falls_back_to_401_not_500():
    with pytest.raises(HTTPException) as e:
        caller_from_request(_req(cookies={SESSION_COOKIE: "nope.nope"}))
    assert e.value.status_code == 401


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class _Logo:
    def __init__(self, url: str):
        self.content = url.encode()

    def raise_for_status(self):
        pass


def test_a_bank_logo_is_fetched_once_per_ttl_and_the_cache_stays_capped(monkeypatch):
    import httpx

    from finance_tracker.adapters import enable_banking
    from finance_tracker.adapters.enable_banking import BANKS, Bank
    from finance_tracker.app.routes import session
    from finance_tracker.app.store.core import QueryCache

    clock, fetched = _Clock(), []

    def fake_get(url, **kwargs):
        fetched.append(url)
        return _Logo(url)

    banks = {
        bank.bank_id: bank for bank in (*BANKS.values(), Bank("ZABA", "Zagrebačka banka", "HR"))
    }
    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(enable_banking, "BANKS", banks)
    monkeypatch.setattr(session, "_BRANDS", QueryCache(ttl=60, max_entries=2, clock=clock))
    first = session.brand("pbz").body
    assert session.brand("pbz").body == first and len(fetched) == 1
    clock.now += 61
    session.brand("pbz")
    assert len(fetched) == 2
    session.brand("revolut")
    session.brand("zaba")
    assert len(session._BRANDS) == 2
    # Enable Banking's spelling of the name, not our upper-case bank_id (which is a 404 there)
    assert fetched[-2:] == [
        "https://enablebanking.com/brands/HR/Revolut/",
        "https://enablebanking.com/brands/HR/Zagrebačka banka/",
    ]


def test_a_logo_of_an_unknown_bank_is_a_404_without_a_fetch(monkeypatch):
    import httpx

    from finance_tracker.app.routes import session

    monkeypatch.setattr(httpx, "get", lambda url, **kwargs: pytest.fail("fetched"))
    with pytest.raises(HTTPException) as e:
        session.brand("not-a-bank")
    assert e.value.status_code == 404


def test_a_failed_logo_fetch_is_a_404_and_is_not_cached(monkeypatch):
    import httpx

    from finance_tracker.app.routes import session
    from finance_tracker.app.store.core import QueryCache

    def failing_get(url, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(httpx, "get", failing_get)
    monkeypatch.setattr(session, "_BRANDS", QueryCache(ttl=60, max_entries=2))
    with pytest.raises(HTTPException) as e:
        session.brand("pbz")
    assert e.value.status_code == 404 and len(session._BRANDS) == 0

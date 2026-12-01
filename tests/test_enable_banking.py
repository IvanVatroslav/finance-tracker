import json
import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from finance_tracker.adapters.enable_banking import (
    BANKS,
    STRATEGY_LONGEST,
    BankError,
    BankErrorReason,
    EnableBankingClient,
    SourceAccount,
    bank_for_aspsp,
    map_transaction,
    merchant_from_remittance,
)
from finance_tracker.contract import Direction, Provider, Status

FIXTURE = Path(__file__).parent / "fixtures" / "eb_transactions_sample.json"
ACCOUNT = SourceAccount(
    user_id="u1",
    account_id="pbz-main",
    account_uid="00000000-0000-0000-0000-000000000000",
    holder_name="TEST HOLDER",
    bank_id="PBZ",
)


@pytest.fixture(scope="module")
def rows():
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return {r["entry_reference"]: map_transaction(r, ACCOUNT) for r in raw}


def test_card_payment_uses_remittance_merchant_not_own_name(rows):
    t = rows["500000000001"]
    assert t.amount == Decimal("-41.78")
    assert t.direction == Direction.DEBIT
    assert t.status == Status.BOOKED
    assert t.counterparty_name == "PBZ POS PBZTTIFONBPJARUN ZAGREB"
    assert t.counterparty_name_norm == "TIFONBPJARUN ZAGREB"
    assert t.remittance_info == "HR0541572-0000000000-1804 | PBZ POS PBZTTIFONBPJARUN ZAGREB"
    assert t.provider == Provider.ENABLE_BANKING
    assert t.raw_ref == f"{ACCOUNT.account_uid}/500000000001"


def test_holder_name_match_is_case_insensitive_and_pending_maps(rows):
    t = rows["500000000002"]
    assert t.counterparty_name == "POS BOLT.EU/D/2504161541 Viimsi"
    assert t.status == Status.PENDING
    assert t.value_date is None
    assert t.booking_date == date(2025, 4, 17)


def test_credit_from_own_name_falls_back_to_remittance(rows):
    t = rows["500000000003"]
    assert t.amount == Decimal("0.96")
    assert t.direction == Direction.CREDIT
    assert t.counterparty_name.startswith("NAPLATA NAKNADE")
    assert t.counterparty_iban == "HR1111111111111111111"


def test_dash_creditor_is_treated_as_missing(rows):
    t = rows["500000000004"]
    assert t.counterparty_name == "NAKNADA ZA VOĐENJE ŽIRO RAČUNA"
    assert t.counterparty_iban is None


def test_real_counterparty_is_kept(rows):
    t = rows["500000000005"]
    assert t.counterparty_name == "SOME EMPLOYER D.O.O."
    assert t.amount == Decimal("1500.00")
    assert t.counterparty_iban == "HR2222222222222222222"


def test_transaction_ids_unique_and_stable(rows):
    ids = [t.transaction_id for t in rows.values()]
    assert len(set(ids)) == len(ids)
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))[0]
    assert map_transaction(raw, ACCOUNT).transaction_id == rows["500000000001"].transaction_id


@pytest.mark.parametrize(
    "lines, expected",
    [
        (None, None),
        ([], None),
        (["HR99"], None),
        (["HR0541572-3215407015-1804", "KONZUM ZAGREB"], "KONZUM ZAGREB"),
        (["HR00 123-456", "", "  ", "LIDL"], "LIDL"),
        (["PLACA ZA 08/2026"], "PLACA ZA 08/2026"),
    ],
)
def test_merchant_from_remittance(lines, expected):
    assert merchant_from_remittance(lines) == expected


@pytest.mark.parametrize(
    "sent, kept",
    [
        (None, None),
        ({"description": None, "code": "TOPUP", "sub_code": None}, "TOPUP"),
        ({"description": "Card", "code": "CARD_PAYMENT", "sub_code": "ATM"}, "CARD_PAYMENT/ATM"),
        ({"description": None, "code": None, "sub_code": None}, None),
        ("PMNT", "PMNT"),
    ],
)
def test_the_bank_transaction_code_object_of_revolut_becomes_its_code(sent, kept):
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))[0]
    raw["bank_transaction_code"] = sent
    assert map_transaction(raw, ACCOUNT).bank_transaction_code == kept


def test_missing_entry_reference_rejected():
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))[0]
    raw["entry_reference"] = None
    with pytest.raises(ValueError):
        map_transaction(raw, ACCOUNT)


# ---- errors: bodies shaped like the documented ErrorResponse {message, code, error, detail} ----

UID = "00000000-0000-0000-0000-000000000000"


@pytest.fixture(scope="module")
def private_key_pem():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def _client(private_key_pem, handler, slept=None):
    """slept collects the retry waits instead of sleeping them."""
    waits = [] if slept is None else slept
    return EnableBankingClient(
        "app-id", private_key_pem, transport=httpx.MockTransport(handler), sleep=waits.append
    )


def _answer(status, body):
    return lambda request: httpx.Response(status, json=body)


def _error_body(status, code, message, detail=None):
    return {"message": message, "code": status, "error": code, "detail": detail}


@pytest.mark.parametrize(
    "status, code, reason",
    [
        (401, "EXPIRED_SESSION", BankErrorReason.CONSENT),
        (401, "REVOKED_SESSION", BankErrorReason.CONSENT),
        (400, "CLOSED_SESSION", BankErrorReason.CONSENT),
        (422, "ASPSP_PSU_ACTION_REQUIRED", BankErrorReason.CONSENT),
        (400, "ASPSP_ERROR", BankErrorReason.BANK_UNAVAILABLE),
        (408, "ASPSP_TIMEOUT", BankErrorReason.BANK_UNAVAILABLE),
        (429, "ASPSP_RATE_LIMIT_EXCEEDED", BankErrorReason.RATE_LIMITED),
        (422, "WRONG_TRANSACTIONS_PERIOD", BankErrorReason.INVALID_REQUEST),
        (403, "ACCESS_DENIED", BankErrorReason.APP_ACCESS),
        (500, None, BankErrorReason.BANK_UNAVAILABLE),
        (429, None, BankErrorReason.RATE_LIMITED),
        (400, "A_CODE_ADDED_LATER", BankErrorReason.INVALID_REQUEST),
    ],
)
def test_a_failed_call_is_classified_by_code_then_status(private_key_pem, status, code, reason):
    body = _error_body(status, code, "Something went wrong")
    client = _client(private_key_pem, _answer(status, body))
    with pytest.raises(BankError) as caught:
        list(client.transactions(UID, date(2026, 9, 24)))
    assert caught.value.reason == reason
    assert caught.value.status == status
    assert caught.value.provider_code == code
    assert caught.value.operation == "transactions"


def test_the_error_names_the_code_the_message_and_the_detail(private_key_pem):
    body = _error_body(
        422, "PSU_HEADER_NOT_PROVIDED", "Required PSU header is not provided", "psuIpAddress"
    )
    client = _client(private_key_pem, _answer(422, body))
    with pytest.raises(BankError) as caught:
        client.balances(UID)
    text = str(caught.value)
    assert "balances failed: invalid_request" in text
    assert "PSU_HEADER_NOT_PROVIDED" in text
    assert "Required PSU header is not provided (psuIpAddress)" in text
    assert "Control Panel" not in caught.value.hint  # an invalid request is not an app problem


def test_a_non_json_error_page_keeps_its_text(private_key_pem):
    client = _client(
        private_key_pem, lambda request: httpx.Response(502, text="<h1>Bad gateway</h1>")
    )
    with pytest.raises(BankError) as caught:
        client.balances(UID)
    assert caught.value.reason == BankErrorReason.BANK_UNAVAILABLE
    assert caught.value.provider_code is None
    assert "Bad gateway" in caught.value.message


def test_a_network_failure_is_bank_unavailable(private_key_pem):
    def refuse(request):
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(BankError) as caught:
        _client(private_key_pem, refuse).balances(UID)
    assert caught.value.reason == BankErrorReason.BANK_UNAVAILABLE
    assert caught.value.status is None


def test_consent_errors_tell_the_human_how_to_renew(private_key_pem):
    body = _error_body(401, "EXPIRED_SESSION", "Session is expired")
    with pytest.raises(BankError) as caught:
        _client(private_key_pem, _answer(401, body)).balances(UID)
    assert "Obnovi suglasnost" in caught.value.hint
    assert "register_session.py" in caught.value.hint


def test_success_pages_through_the_continuation_key(private_key_pem):
    pages = {
        None: {"transactions": [{"entry_reference": "1"}], "continuation_key": "k2"},
        "k2": {"transactions": [{"entry_reference": "2"}], "continuation_key": None},
    }

    def handler(request):
        assert request.url.params["date_from"] == "2026-09-24"
        assert request.headers["Authorization"].startswith("Bearer ")
        return httpx.Response(200, json=pages[request.url.params.get("continuation_key")])

    rows = list(_client(private_key_pem, handler).transactions(UID, date(2026, 9, 24)))
    assert [row["entry_reference"] for row in rows] == ["1", "2"]


def test_the_fetch_strategy_is_sent_only_when_asked_for(private_key_pem):
    seen = []

    def handler(request):
        seen.append(request.url.params.get("strategy"))
        return httpx.Response(200, json={"transactions": [], "continuation_key": None})

    client = _client(private_key_pem, handler)
    list(client.transactions(UID, date(2024, 10, 1), STRATEGY_LONGEST))
    list(client.transactions(UID, date(2026, 9, 24)))
    assert seen == ["longest", None]


# ---- the banks the app can connect ----


def test_the_consent_is_started_at_the_chosen_bank(private_key_pem):
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"url": "https://bank.example/login"})

    url = _client(private_key_pem, handler).start_auth(
        aspsp=BANKS["REVOLUT"].aspsp,
        redirect_url="https://app.example/callback",
        state="s",
        valid_until=datetime(2027, 3, 29, 12, 0, 0, 500, tzinfo=UTC),
    )
    assert url == "https://bank.example/login"
    assert sent[0]["aspsp"] == {"name": "Revolut", "country": "HR"}
    assert sent[0]["access"] == {"valid_until": "2027-03-29T12:00:00+00:00"}


def test_a_session_names_its_bank_by_the_aspsp_and_an_unknown_one_is_refused():
    assert bank_for_aspsp({"name": "PBZ", "country": "HR"}).bank_id == "PBZ"
    assert bank_for_aspsp({"name": "Revolut", "country": "HR"}).bank_id == "REVOLUT"
    # the same name under another country is another ASPSP entry: not registered, not guessed
    with pytest.raises(ValueError, match="'Revolut' in 'LT'"):
        bank_for_aspsp({"name": "Revolut", "country": "LT"})


# ---- one retry for transient errors ----


def _sequence(*responses):
    """A handler answering with the given (status, body) pairs in turn; counts the calls."""
    calls = []

    def handler(request):
        status, body = responses[len(calls)]
        calls.append(request)
        return httpx.Response(status, json=body)

    return handler, calls


BALANCES = {"balances": [{"balance_type": "XPCD"}]}


@pytest.mark.parametrize(
    "status, code",
    [(500, None), (503, None), (429, None), (400, "ASPSP_ERROR"), (408, "ASPSP_TIMEOUT")],
)
def test_a_transient_failure_is_retried_once_after_a_minute(private_key_pem, caplog, status, code):
    handler, calls = _sequence((status, _error_body(status, code, "temporary")), (200, BALANCES))
    slept = []
    with caplog.at_level(logging.WARNING, logger="enable_banking"):
        balances = _client(private_key_pem, handler, slept).balances(UID)
    assert balances == BALANCES["balances"]
    assert len(calls) == 2
    assert slept == [60]
    [warning] = caplog.records
    assert "retrying once in 60 s" in warning.getMessage()


def test_a_second_transient_failure_is_raised_not_retried_again(private_key_pem):
    body = _error_body(500, "ASPSP_ERROR", "Error interacting with ASPSP")
    handler, calls = _sequence((500, body), (500, body), (200, BALANCES))
    slept = []
    with pytest.raises(BankError) as caught:
        _client(private_key_pem, handler, slept).balances(UID)
    assert caught.value.reason == BankErrorReason.BANK_UNAVAILABLE
    assert len(calls) == 2
    assert slept == [60]


@pytest.mark.parametrize(
    "status, code",
    [
        (401, "EXPIRED_SESSION"),
        (422, "WRONG_TRANSACTIONS_PERIOD"),
        (403, "ACCESS_DENIED"),
        (400, None),
        (429, "ASPSP_RATE_LIMIT_EXCEEDED"),
    ],
)
def test_consent_request_app_and_bank_quota_errors_are_not_retried(private_key_pem, status, code):
    handler, calls = _sequence((status, _error_body(status, code, "no")), (200, BALANCES))
    slept = []
    with pytest.raises(BankError):
        _client(private_key_pem, handler, slept).balances(UID)
    assert len(calls) == 1
    assert slept == []


def test_a_network_failure_is_retried_once(private_key_pem):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200, json=BALANCES)

    slept = []
    assert _client(private_key_pem, handler, slept).balances(UID) == BALANCES["balances"]
    assert slept == [60]


def test_a_malformed_success_body_is_not_retried(private_key_pem):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, text="not json")

    slept = []
    with pytest.raises(ValueError):
        _client(private_key_pem, handler, slept).balances(UID)
    assert len(calls) == 1
    assert slept == []


def test_the_consent_calls_are_never_retried(private_key_pem):
    handler, calls = _sequence((503, _error_body(503, None, "down")), (200, {"url": "x"}))
    slept = []
    with pytest.raises(BankError):
        _client(private_key_pem, handler, slept).create_session("code")
    assert len(calls) == 1
    assert slept == []

import logging
from datetime import UTC, date, datetime, timedelta

import pytest

from finance_tracker.accounts import accounts_from_session, skipped_currencies
from finance_tracker.adapters.enable_banking import BankError, BankErrorReason
from finance_tracker.jobs.ingest import (
    consent_state,
    fetch_strategy,
    record_sync_failure,
    select_new,
    since_date,
    superseded_pending,
    sync_accounts,
)

SESSION = {
    "session_id": "s",
    "access": {"valid_until": "2027-03-18T16:36:21Z", "transactions": True, "balances": True},
    "aspsp": {"name": "PBZ", "country": "HR"},
    "accounts": [
        {
            "uid": "aaaa-1",
            "account_id": {"iban": "HR0000000000000007015"},
            "currency": "EUR",
            "product": "Tekući račun u eurima",
            "name": "TEST HOLDER",
        },
        {
            "uid": "bbbb-2",
            "account_id": {"iban": None},
            "currency": "EUR",
            "product": None,
            "name": None,
        },
    ],
}


def test_accounts_from_session_masks_iban_and_stable_ids():
    accs = accounts_from_session(SESSION, "owner")
    assert [a.account_id for a in accs] == ["pbz-7015", "pbz-bbbb-2"]
    assert accs[0].iban_masked == "7015"
    assert accs[1].iban_masked is None
    assert accs[0].holder_name == "TEST HOLDER"
    assert accs[0].consent_valid_until == datetime(2027, 3, 18, 16, 36, 21, tzinfo=UTC)
    assert accs[0].provider == "enable_banking"


REVOLUT_SESSION = {
    "session_id": "r",
    "access": {"valid_until": "2027-03-29T10:00:00Z"},
    "aspsp": {"name": "Revolut", "country": "HR"},
    "accounts": [
        {"uid": "eur-1", "account_id": {"iban": "LT000000000000004321"}, "currency": "EUR"},
        {"uid": "usd-1", "account_id": {"iban": "LT000000000000004321"}, "currency": "USD"},
        {"uid": "multi-1", "account_id": {"iban": None}, "currency": "XXX"},
    ],
}


def test_the_bank_comes_from_the_session_and_only_euro_accounts_are_linked():
    accs = accounts_from_session(REVOLUT_SESSION, "owner")
    assert [(a.account_id, a.bank_id, a.currency) for a in accs] == [
        ("revolut-4321", "REVOLUT", "EUR")
    ]
    assert skipped_currencies(REVOLUT_SESSION) == ["USD", "XXX"]
    assert skipped_currencies(SESSION) == []


def test_two_euro_accounts_under_one_iban_are_refused_not_merged():
    twin = {"uid": "eur-2", "account_id": {"iban": "LT000000000000004321"}, "currency": "EUR"}
    session = {**REVOLUT_SESSION, "accounts": [*REVOLUT_SESSION["accounts"], twin]}
    with pytest.raises(ValueError, match="revolut-4321"):
        accounts_from_session(session, "owner")


def test_a_session_of_an_unregistered_bank_links_nothing():
    with pytest.raises(ValueError, match="no bank registered"):
        accounts_from_session({**SESSION, "aspsp": {"name": "OTP banka", "country": "HR"}}, "owner")


def test_only_a_first_pull_asks_for_the_longest_history():
    assert fetch_strategy(None) == "longest"
    assert fetch_strategy(date(2026, 9, 20)) is None


def test_since_date():
    today = date(2026, 9, 20)
    assert since_date(None, today) == date(2024, 9, 20)
    assert since_date(date(2026, 9, 20), today) == date(2026, 9, 17)
    assert since_date(date(2026, 9, 20), today, backfill_from=date(2024, 1, 1)) == date(2024, 1, 1)


def test_select_new_skips_booked_and_duplicates():
    rows = [
        {"entry_reference": "1", "status": "BOOK"},
        {"entry_reference": "2", "status": "PDNG"},
        {"entry_reference": "2", "status": "PDNG"},
        {"entry_reference": "3", "status": "BOOK"},
        {"entry_reference": None},
    ]
    assert [r["entry_reference"] for r in select_new(rows, {"1"})] == ["2", "3"]


def test_consent_state():
    now = datetime(2026, 9, 20, tzinfo=UTC)
    assert consent_state(None, now) == "unknown"
    assert consent_state(now - timedelta(seconds=1), now) == "expired"
    assert consent_state(now + timedelta(days=3), now) == "expiring"
    assert consent_state(now + timedelta(days=30), now) == "active"


def test_superseded_pending_marks_only_what_the_bank_dropped():
    stored = {
        "p1": {"entry_reference": "p1", "status": "pending", "amount": "-8.70"},
        "p2": {"entry_reference": "p2", "status": "pending", "amount": "-20.00"},
    }
    got = superseded_pending(stored, reported={"p2", "b9"})
    assert [r["entry_reference"] for r in got] == ["p1"]
    assert got[0]["status"] == "superseded"
    assert stored["p1"]["status"] == "pending"  # the stored copy is untouched


def _expired(account):
    raise BankError(
        reason=BankErrorReason.CONSENT,
        status=401,
        provider_code="EXPIRED_SESSION",
        message="Session is expired",
        operation="transactions",
    )


def _recorder(recorded):
    return lambda account, reason: recorded.append((account["account_id"], reason))


def test_a_bank_error_is_logged_with_reason_and_hint_and_the_others_still_sync(caplog):
    synced = []

    def sync_one(account):
        if account["account_id"] == "pbz-1111":
            _expired(account)
        synced.append(account["account_id"])
        return {"account_id": account["account_id"], "loaded": 3}

    recorded = []
    accounts = [{"account_id": "pbz-1111"}, {"account_id": "pbz-2222"}]
    with caplog.at_level(logging.INFO, logger="ingest"):
        failures = sync_accounts(accounts, sync_one, _recorder(recorded))
    assert failures == 1
    assert synced == ["pbz-2222"]
    assert recorded == [("pbz-1111", BankErrorReason.CONSENT)]  # the app shows why
    [error] = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert "pbz-1111" in error.getMessage()
    assert "consent" in error.getMessage()
    assert "EXPIRED_SESSION" in error.getMessage()
    assert "Obnovi suglasnost" in error.getMessage()
    assert error.exc_info is None  # a classified bank error needs no traceback
    # structured fields for the JSON log and the alert (jsonPayload.reason)
    assert (error.account_id, error.reason, error.status) == ("pbz-1111", "consent", 401)
    assert error.provider_code == "EXPIRED_SESSION"
    assert isinstance(error.duration_ms, int)


def test_an_unexpected_error_keeps_its_traceback(caplog):
    def sync_one(account):
        raise ValueError("transaction without entry_reference")

    recorded = []
    with caplog.at_level(logging.INFO, logger="ingest"):
        assert sync_accounts([{"account_id": "pbz-1111"}], sync_one, _recorder(recorded)) == 1
    [error] = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert "unexpected" in error.getMessage()
    assert error.exc_info is not None
    assert recorded == [("pbz-1111", BankErrorReason.UNEXPECTED)]


def test_a_failure_to_record_the_error_is_logged_and_the_loop_goes_on(caplog):
    def broken_record(account, reason):
        raise RuntimeError("BigQuery unavailable")

    accounts = [{"account_id": "pbz-1111"}, {"account_id": "pbz-2222"}]
    with caplog.at_level(logging.INFO, logger="ingest"):
        assert sync_accounts(accounts, _expired, broken_record) == 2
    messages = [record.getMessage() for record in caplog.records]
    assert messages.count("could not record the failed sync of pbz-1111") == 1
    assert messages.count("could not record the failed sync of pbz-2222") == 1


class _FakeBQ:
    def __init__(self):
        self.statements = []

    def query(self, sql, job_config=None):
        params = {p.name: p.value for p in job_config.query_parameters}
        self.statements.append((sql, params))
        return self

    def result(self):
        return []


def test_the_failure_is_stamped_on_the_account_by_its_bank_uid():
    bq = _FakeBQ()
    now = datetime(2026, 9, 27, 4, 0, tzinfo=UTC)
    account = {"account_id": "pbz-1111", "provider_account_uid": "aaaa-1"}
    record_sync_failure(bq, "p", account, BankErrorReason.BANK_UNAVAILABLE, now)
    [(sql, params)] = bq.statements
    assert "set last_sync_error_at = @now, last_sync_error_reason = @reason" in sql
    assert params == {"now": now, "reason": "bank_unavailable", "uid": "aaaa-1"}

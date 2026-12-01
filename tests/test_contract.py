from datetime import date
from decimal import Decimal

import pytest

from finance_tracker.contract import Direction, Provider, Transaction, normalize_counterparty


def _txn(**kw) -> Transaction:
    base = {
        "user_id": "u1",
        "account_id": "acc1",
        "bank_id": "PBZ",
        "provider": Provider.CSV,
        "booking_date": date(2026, 9, 1),
        "amount": Decimal("-12.50"),
        "currency": "eur",
        "counterparty_name": "KONZUM 0123 ZAGREB",
        "row_number": 1,
    }
    base.update(kw)
    return Transaction(**base)


def test_direction_from_sign():
    assert _txn(amount=Decimal(-1)).direction == Direction.DEBIT
    assert _txn(amount=Decimal(1)).direction == Direction.CREDIT


def test_currency_uppercased():
    assert _txn().currency == "EUR"


def test_transaction_id_prefers_entry_reference():
    a = _txn(provider=Provider.ENABLE_BANKING, entry_reference="ref-1", row_number=None)
    b = _txn(
        provider=Provider.ENABLE_BANKING,
        entry_reference="ref-1",
        row_number=None,
        amount=Decimal(-99),
    )
    assert a.transaction_id == b.transaction_id  # same natural key, amount is not part of it


def test_transaction_id_csv_fallback_is_stable_and_row_sensitive():
    assert _txn(row_number=1).transaction_id == _txn(row_number=1).transaction_id
    assert _txn(row_number=1).transaction_id != _txn(row_number=2).transaction_id


def test_transaction_id_without_any_key_fails():
    with pytest.raises(ValueError):
        _ = _txn(row_number=None).transaction_id


# Examples the dbt macro normalize_counterparty must agree with. Extend when rules change.
@pytest.mark.parametrize(
    "raw, norm",
    [
        (None, None),
        ("", None),
        ("konzum zagreb", "KONZUM ZAGREB"),
        ("POS KONZUM 0123456 ZAGREB", "KONZUM ZAGREB"),
        ("LIDL 1234****5678 SPLIT", "LIDL SPLIT"),
        ("ATM PBZ ***1234", "PBZ"),
        ("  Netflix.com  ", "NETFLIX.COM"),
        ("INA 12345 RIJEKA", "INA RIJEKA"),
        ("A1 HRVATSKA", "A1 HRVATSKA"),
        ("REZERVACIJA POS PLAĆANJE WOLT ZAGREB HR", "WOLT ZAGREB HR"),
        ("PBZ POS PBZTTIFONBPJARUN ZAGREB", "TIFONBPJARUN ZAGREB"),
        ("PBZ POS PBZ9KAUFLAND ZAGREB", "KAUFLAND ZAGREB"),
        ("PBZ POS PBZ8LIDLLHR0196 ZAGREB", "LIDLLHR ZAGREB"),
        ("PBZ POS PBZ7DMK056 ZAGREB", "DMK056 ZAGREB"),
        ("LIDL HRVATSKA DOO P-19 ZAGREB", "LIDL HRVATSKA DOO ZAGREB"),
        ("PJ28 - GF ZAGREB", "GF ZAGREB"),
        ("DECATHLON P-876 ZAGREB", "DECATHLON ZAGREB"),
        ("KONZUMP0243 ZAGREB", "KONZUMP ZAGREB"),
        ("GRADSKALJEKARNAOJ65 ZAGREB", "GRADSKALJEKARNAOJ ZAGREB"),
        ("GYMS4YOU.COM ZAGREB", "GYMS4YOU.COM ZAGREB"),
        ("WWW.AMAZON* 404-0164", "WWW.AMAZON* 404-0164"),
        ("PBZ CARD", "PBZ CARD"),
        ("POVRAT TRANS. 009ODOBRENJE-WWW.AMAZON* 404-0164", "WWW.AMAZON* 404-0164"),
        ("POVRAT POS ODOBRENJE-KEKS PAY ZAGREB", "KEKS PAY ZAGREB"),
        ("POS GOTHNROCK.COM VILNIUS  39,92 (840)", "GOTHNROCK.COM VILNIUS"),
        ("POS GOOGLE CLOUD 98VXV2 DUBLIN 7,66 (840)", "GOOGLE CLOUD 98VXV2 DUBLIN"),
        ("PBZ9 NESTO", "PBZ9 NESTO"),
        ("KEKS*TIHOMIR PAVIC ZAGREB", "KEKS*TIHOMIR PAVIC ZAGREB"),
    ],
)
def test_normalize_counterparty(raw, norm):
    assert normalize_counterparty(raw) == norm


def test_trading212_snapshot_shape():
    from finance_tracker.adapters.trading212 import Trading212Client, snapshot

    class _FakeResponse:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class _FakeHttp:
        def __init__(self):
            self.headers: dict[str, str] = {}

        def get(self, url, headers=None):
            self.headers = headers or {}
            if url.endswith("/summary"):
                return _FakeResponse(
                    {
                        "currency": "EUR",
                        "totalValue": 1234.56,
                        "cash": {"availableToTrade": 34.56},
                        "investments": {"currentValue": 1200.0, "unrealizedProfitLoss": 120.5},
                    }
                )
            return _FakeResponse([{"ticker": "VWCE"}, {"ticker": "AAPL"}])

    http = _FakeHttp()
    row = snapshot(Trading212Client("key-only", client=http), "u_test")
    assert http.headers["Authorization"] == "key-only"  # legacy key, no Basic
    assert row["provider"] == "trading212" and row["positions_count"] == 2
    assert row["total_value"] == 1234.56 and row["cash"] == 34.56
    assert row["invested_value"] == 1200.0 and row["unrealized_pl"] == 120.5
    assert row["payload"]["summary"]["currency"] == "EUR"
    basic = Trading212Client("k", "s", client=http)
    basic.summary()
    assert http.headers["Authorization"].startswith("Basic ")

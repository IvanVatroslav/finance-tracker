from datetime import date

from finance_tracker.app.store.categories import category_slug
from finance_tracker.app.store.manual import ManualEntry, manual_row, manual_transaction_id
from finance_tracker.contract import Provider, Transaction


def test_category_slug_is_ascii_and_stable():
    assert category_slug("Kućni ljubimci") == "u_kucni_ljubimci"
    assert category_slug("  Šport & rekreacija ") == "u_sport_rekreacija"
    assert category_slug("!!!") == "u_kategorija"
    assert len(category_slug("x" * 80)) <= 32


def test_manual_transaction_id_matches_the_contract():
    """staging derives sha256(provider|account_id|entry_reference); the app must agree."""
    ref = "abc123"
    t = Transaction(
        user_id="u",
        account_id="manual",
        bank_id="MANUAL",
        provider=Provider.CSV,  # any provider with an entry_reference path
        booking_date=date(2026, 9, 21),
        amount=-10,
        currency="EUR",
        counterparty_name="Kava",
        entry_reference=ref,
        row_number=None,
    )
    # the contract hashes provider|account|ref; for provider 'manual' the app does the same
    assert manual_transaction_id(ref) != t.transaction_id
    assert (
        manual_transaction_id(ref)
        == __import__("hashlib").sha256(b"manual|manual|abc123").hexdigest()
    )


def test_manual_row_shapes_spend_and_income():
    r = manual_row(
        "r1",
        ManualEntry(
            booking_date=date(2026, 9, 21),
            amount=-12.5,
            name="Kava",
            note=None,
            category_id="dining",
        ),
    )
    assert r["spend"] == 12.5 and r["spend_net"] == 12.5 and r["income"] == 0
    assert r["category_id"] == "dining" and r["category_source"] == "override"
    assert r["month"] == "2026-09-01" and r["account_id"] == "manual"
    i = manual_row(
        "r2",
        ManualEntry(
            booking_date=date(2026, 9, 1),
            amount=300,
            name="Freelance",
            note="x",
            category_id="income",
        ),
    )
    assert i["income"] == 300 and i["spend"] == 0
    u = manual_row(
        "r3",
        ManualEntry(
            booking_date=date(2026, 9, 1), amount=-5, name="?", note=None, category_id=None
        ),
    )
    assert u["category_id"] == "other" and u["category_source"] == "none"

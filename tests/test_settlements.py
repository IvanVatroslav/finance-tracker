"""Keks settlements: credits group under the bill they most likely paid back, a bill is never
over-covered, a confirmed link moves the credit onto the bill's merchant and category, and a
write only touches the caller's own rows."""

import time
from datetime import date

from finance_tracker.app.store import Stores
from finance_tracker.app.store.core import QueryCache
from finance_tracker.app.store.snapshot import Snapshot
from finance_tracker.settlements import apply_settlements, suggestions

TODAY = date(2026, 9, 22)


def row(id_, day, amount, category="dining", merchant="pedro_pite", display="Pedro Pite", **kw):
    spend = -amount if amount < 0 else 0.0
    return {
        "transaction_id": id_,
        "booking_date": day,
        "amount": amount,
        "category_id": category,
        "category_source": "rule",
        "merchant_key": merchant,
        "merchant_display": display,
        "counterparty_name": kw.get("name", display.upper()),
        "is_transfer": kw.get("transfer", False),
        "is_person": merchant == "keks_person",
        "spend": spend,
        "refund": amount if merchant == "keks_person" and amount > 0 else 0.0,
        "income": 0.0,
        "spend_net": spend - (amount if merchant == "keks_person" and amount > 0 else 0.0),
        "month": day[:7] + "-01",
        "status": "booked",
        "account_id": "a1",
    }


def keks(id_, day, amount, name="ANA"):
    return row(id_, day, amount, "people", "keks_person", "Keks Pay (osobe)", name=name)


TXNS = [
    keks("k3", "2026-09-14", 30.0, "IVO"),
    keks("k2", "2026-09-13", 40.0, "ANA"),
    keks("k1", "2026-09-12", 45.0, "MARA"),
    row("bill", "2026-09-12", -120.0),
    row("shop", "2026-09-11", -300.0, "shopping", "zara", "Zara"),
    keks("k0", "2026-08-01", 10.0),  # nothing paid in the week before: stays in Osobe
    row("atm", "2026-09-12", -200.0, "cash", "atm", "Bankomat"),
]


def test_credits_group_under_the_social_bill_and_never_over_cover_it():
    got = suggestions(TXNS, [], TODAY)
    assert [g["bill"]["transaction_id"] for g in got] == ["bill"]  # a dinner beats a shop
    first = got[0]
    # 45 + 40 fit under 120; the third (30) would make it 115, still under
    assert [c["transaction_id"] for c in first["credits"]] == ["k1", "k2", "k3"]
    assert first["total"] == 115.0
    small = [
        keks("x1", "2026-09-12", 100.0),
        keks("x2", "2026-09-13", 50.0),
        row("b", "2026-09-12", -120.0),
    ]
    got = suggestions(small, [], TODAY)
    # the second credit does not fit the dinner any more, and there is no other bill
    assert [[c["transaction_id"] for c in g["credits"]] for g in got] == [["x1"]]


def test_decided_credits_are_not_suggested_again():
    links = [
        {"credit_transaction_id": "k1", "bill_transaction_id": "bill"},
        {"credit_transaction_id": "k2", "bill_transaction_id": None},
    ]
    got = suggestions(TXNS, links, TODAY)
    assert [c["transaction_id"] for c in got[0]["credits"]] == ["k3"]


def test_a_link_moves_the_credit_onto_the_bill():
    txns = [dict(r) for r in TXNS]
    apply_settlements(
        txns,
        [
            {"credit_transaction_id": "k1", "bill_transaction_id": "bill"},
            {"credit_transaction_id": "k2", "bill_transaction_id": None},
        ],
    )
    by = {r["transaction_id"]: r for r in txns}
    assert by["k1"]["merchant_key"] == "pedro_pite" and by["k1"]["category_id"] == "dining"
    assert by["k1"]["merchant_display"] == "Vraćeno: Pedro Pite" and not by["k1"]["is_person"]
    assert by["k2"]["category_id"] == "people"  # "no" leaves it in Osobe
    # idempotent: a snapshot already baked by the marts gets the same values again
    apply_settlements(txns, [{"credit_transaction_id": "k1", "bill_transaction_id": "bill"}])
    assert by["k1"]["merchant_display"] == "Vraćeno: Pedro Pite"


class _Job:
    num_dml_affected_rows = 1

    def result(self):
        return []


class _FakeBQ:
    def __init__(self):
        self.calls = []

    def query(self, sql, job_config=None):
        params = {
            p.name: getattr(p, "values", None) or p.value for p in job_config.query_parameters
        }
        self.calls.append((sql, params))
        return _Job()


def _stores(bq):
    q = Stores(bq, "p", QueryCache(ttl=60))
    q.snapshots._snapshots["u1"] = Snapshot(
        loaded_at=time.monotonic(), txns=[dict(r) for r in TXNS]
    )
    q.categories.categories = lambda user_id=None: []  # derive reads names only
    return q


def test_settle_writes_for_the_caller_and_shows_at_once():
    bq = _FakeBQ()
    q = _stores(bq)
    assert q.settlements.settle("u1", "bill", ["k1", "k2"]) is True
    sql, params = bq.calls[0]
    assert "insert into `p.core.settlement_links`" in sql
    assert params == {"user_id": "u1", "bill": "bill", "credits": ["k1", "k2"]}
    by = {r["transaction_id"]: r for r in q.snapshots._snapshots["u1"].txns}
    assert by["k1"]["category_id"] == "dining"
    assert [
        c["transaction_id"] for g in q.settlements.settlements("u1", TODAY) for c in g["credits"]
    ] == ["k3"]


def test_settle_refuses_what_is_not_a_keks_credit_or_a_bill():
    bq = _FakeBQ()
    q = _stores(bq)
    assert q.settlements.settle("u1", "bill", ["shop"]) is False  # a payment is not a credit
    assert q.settlements.settle("u1", "k3", ["k1"]) is False  # a credit is not a bill
    assert q.settlements.settle("u1", "nope", ["k1"]) is False
    assert bq.calls == []


def test_the_note_names_the_bill():
    from finance_tracker.settlements import keks_sender

    credit = keks("n1", "2026-09-12", 20.0)
    credit["remittance_info"] = 'HR12 | Keks Pay - Ana Anić šalje Ivi Iviću za "zara stvari"'
    assert keks_sender(credit) == ("Ana Anić", "zara stvari")
    # "zara" in the note beats a dinner the same day
    got = suggestions(
        [
            credit,
            row("bill", "2026-09-12", -120.0),
            row("shop", "2026-09-11", -300.0, "shopping", "zara", "Zara"),
        ],
        [],
        TODAY,
    )
    assert got[0]["bill"]["transaction_id"] == "shop"
    assert got[0]["credits"][0]["sender"] == "Ana Anić"


def test_a_stretched_note_still_names_the_place():
    credit = keks("n2", "2026-09-16", 15.0)
    credit["remittance_info"] = 'HR12 | KEKS PAY - Ivo I šalje Ivi za "Pedrooo"'
    bills = [
        row("glovo", "2026-09-16", -30.0, "delivery", "glovo", "Glovo"),
        row("pp", "2026-09-15", -140.0, display="PEDRO PITE ZAGREB"),
    ]
    assert suggestions([credit, *bills], [], TODAY)[0]["bill"]["transaction_id"] == "pp"


def test_a_trip_note_or_a_non_social_bill_is_not_offered():
    def with_note(id_, day, amount, note):
        c = keks(id_, day, amount)
        c["remittance_info"] = f'HR12 | KEKS PAY - Nera F šalje Ivi za "{note}"'
        return c

    txns = [
        with_note("trip", "2026-09-11", 91.0, "Cres"),
        with_note("meal", "2026-09-11", 23.0, "Klopa"),
        with_note("herb", "2026-09-09", 15.0, "Klopa"),
        row("pp", "2026-09-11", -160.0, display="PEDRO PITE ZAGREB"),
        row("iherb", "2026-09-09", -79.0, "health", "iherb", "IHERB.COM"),
    ]
    got = suggestions(txns, [], TODAY)
    assert [
        (g["bill"]["transaction_id"], [c["transaction_id"] for c in g["credits"]]) for g in got
    ] == [("pp", ["meal"])]


def test_a_declined_place_name_still_names_it():
    c = keks("z1", "2026-09-10", 18.0)
    c["remittance_info"] = 'HR12 | KEKS PAY - Stjepan M šalje Ivi za "Zvonce"'
    got = suggestions([c, row("pz", "2026-09-10", -151.0, display="Pri Zvoncu")], [], TODAY)
    assert got and got[0]["bill"]["transaction_id"] == "pz"


def test_delivery_is_never_a_shared_bill():
    got = suggestions(
        [
            keks("g1", "2026-09-12", 10.0),
            row("glovo", "2026-09-12", -24.0, "delivery", "glovo", "Glovo"),
        ],
        [],
        TODAY,
    )
    assert got == []


def test_a_changed_mind_reloads_the_snapshot():
    bq = _FakeBQ()
    q = _stores(bq)
    assert q.settlements.settle("u1", "bill", ["k1"]) is True
    assert "u1" in q.snapshots._snapshots
    assert q.settlements.settle("u1", None, ["k1"]) is True  # "that one was not for the dinner"
    assert bq.calls[1][1]["bill"] is None
    assert "u1" not in q.snapshots._snapshots

"""Analiza > Stanje: snapshots are bank pulls with the nearest broker value; the diff splits the
change into what came in, what went out and what the market did."""

from finance_tracker.snapshots import build, by_granularity, diff
from tests.test_app_snapshot import txn

BAL = [
    {"taken_at": "2026-09-21T04:00:10+00:00", "account_id": "a", "amount": 1000.0},
    {"taken_at": "2026-09-21T04:00:10+00:00", "account_id": "b", "amount": 0.0},
    {"taken_at": "2026-09-22T13:15:00+00:00", "account_id": "a", "amount": 900.0},
    {"taken_at": "2026-09-23T04:00:20+00:00", "account_id": "a", "amount": 700.0},
]
BROKER = [
    {"as_of": "2026-09-21T04:30:00+00:00", "total_value": 5000.0},
    {"as_of": "2026-09-23T04:30:00+00:00", "total_value": 5260.0},
]


def test_a_pull_takes_the_nearest_broker_value_and_says_how_it_was_taken():
    s = build(BAL, BROKER)
    assert [(x["bank"], x["broker"], x["total"], x["source"]) for x in s] == [
        (1000.0, 5000.0, 6000.0, "auto"),
        (900.0, 5000.0, 5900.0, "manual"),
        (700.0, 5260.0, 5960.0, "auto"),
    ]
    assert len(by_granularity(s, "day")) == 3 and len(by_granularity(s, "month")) == 1


def test_the_diff_separates_spending_deposits_and_the_market():
    s = build(BAL, BROKER)
    rows = [
        txn("in", "2026-09-22", 100.0, "income", income=100.0),
        txn("food", "2026-09-22", -40.0, "groceries", merchant="lidl"),
        txn("t212", "2026-09-23", -200.0, "investments", merchant="trading212", transfer=True),
        txn("before", "2026-09-21", -99.0, "groceries"),  # the first snapshot's day: already in it
    ]
    d = diff(s[2], s[0], rows)  # order does not matter
    assert (d["change"], d["hours"], d["per_day"]) == (-40.0, 48.0, -20.0)
    assert (d["income"], d["spend"], d["deposits"]) == (100.0, 40.0, 200.0)
    assert (d["broker_change"], d["market"]) == (260.0, 60.0)
    assert d["invested_untracked"] == 0.0
    assert d["merchants"] == [{"name": "Lidl", "spend": 40.0}]


def test_money_invested_where_no_value_is_read_does_not_pass_for_a_market_loss():
    s = build(BAL, BROKER)
    rows = [
        txn("t212", "2026-09-23", -200.0, "investments", merchant="trading212", transfer=True),
        txn("rev", "2026-09-22", -500.0, "investments", merchant="revolut_invest", transfer=True),
        txn("back", "2026-09-23", 120.0, "investments", merchant="revolut_invest", transfer=True),
    ]
    d = diff(s[0], s[2], rows)
    assert (d["deposits"], d["invested_untracked"]) == (200.0, 380.0)
    # the broker moved 260 with 200 paid in: the Revolut 380 is no part of that
    assert d["market"] == 60.0
    assert (d["income"], d["spend"]) == (0.0, 0.0)


def test_a_broker_connected_in_between_is_not_a_gain():
    s = build(BAL, [{"as_of": "2026-09-23T04:30:00+00:00", "total_value": 5260.0}])
    d = diff(s[0], s[2], [])
    assert (d["change"], d["broker_change"], d["market"]) == (-300.0, None, None)

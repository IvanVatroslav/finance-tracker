"""Pretplate godišnje: today's price times a year, the next charge, and ended plans kept apart."""

import time
from datetime import date

from finance_tracker.app.store import Stores
from finance_tracker.app.store.core import QueryCache
from finance_tracker.app.store.snapshot import Snapshot
from finance_tracker.subscriptions import subscriptions
from tests.test_app_snapshot import txn
from tests.test_bundle import _EmptyBQ

TODAY = date(2026, 9, 23)


def sub(id_: str, day: str, amount: float, merchant: str) -> dict:
    return txn(id_, day, -amount, "subscriptions", merchant=merchant)


def test_monthly_plan_costs_its_last_price_times_twelve():
    rows = [
        sub(f"s{m}", f"2026-0{m}-14", 5.99 if m < 8 else 6.99, "spotify") for m in (5, 6, 7, 8, 9)
    ]
    got = subscriptions(rows, TODAY)
    s = got["active"][0]
    assert (s["price"], s["per_year"], s["cadence"]) == (6.99, 83.88, "monthly")
    assert s["paid_last_12m"] == round(3 * 5.99 + 2 * 6.99, 2)
    assert s["next_charge"] == "2026-10-14"
    assert got["per_year"] == 83.88


def test_usage_on_top_of_a_plan_does_not_move_its_price_or_date():
    rows = [
        sub("a1", "2026-07-30", 112.5, "anthropic"),
        sub("a2", "2026-08-30", 112.5, "anthropic"),
        sub("a3", "2026-09-15", 25.0, "anthropic"),
    ]
    s = subscriptions(rows, TODAY)["active"][0]
    assert (s["price"], s["next_charge"]) == (112.5, "2026-09-30")


def test_a_yearly_plan_and_an_ended_one():
    rows = [
        sub("y1", "2024-11-02", 99.0, "adobe"),
        sub("y2", "2025-11-02", 109.0, "adobe"),
        sub("j1", "2025-05-07", 11.55, "jetbrains"),
        sub("j2", "2025-06-07", 11.55, "jetbrains"),
        txn("g1", "2026-09-10", -40.0, "groceries", merchant="lidl"),
    ]
    got = subscriptions(rows, TODAY)
    [adobe] = got["active"]
    assert (adobe["cadence"], adobe["per_year"], adobe["next_charge"]) == (
        "yearly",
        109.0,
        "2026-11-02",
    )
    assert [s["merchant_key"] for s in got["ended"]] == ["jetbrains"]
    assert got["ended"][0]["paid_total"] == 23.1


def test_one_merchant_with_a_code_in_every_descriptor_is_one_plan():
    rows = [
        {
            **sub("g1", "2026-08-02", 7.21, "GOOGLE*CLOUD KBWKZC"),
            "merchant_display": "Google Cloud",
        },
        {
            **sub("g2", "2026-09-02", 6.77, "GOOGLE*CLOUD MNGW2Z"),
            "merchant_display": "Google Cloud",
        },
    ]
    [s] = subscriptions(rows, TODAY)["active"]
    assert (s["name"], s["charges"]) == ("Google Cloud", 2)


def test_recurring_charges_leave_out_every_plan_active_or_ended():
    stores = Stores(_EmptyBQ(), "p", QueryCache(ttl=60))
    stores.snapshots._snapshots["u1"] = Snapshot(
        loaded_at=time.monotonic(),
        txns=[
            sub("s1", "2026-09-14", 6.99, "spotify"),
            sub("j1", "2025-06-07", 11.55, "jetbrains"),
            txn("h1", "2026-09-11", -38.2, "housing_utilities", merchant="hep"),
        ],
        recurring=[
            {"merchant_key": key, "expected_amount": amount, "last_seen": "2026-08-11"}
            for key, amount in (("hep", 38.2), ("spotify", 6.99), ("jetbrains", 11.55))
        ],
    )
    got = stores.reads.subscriptions("u1", TODAY)
    assert [plan["merchant_key"] for plan in got["active"] + got["ended"]] == [
        "spotify",
        "jetbrains",
    ]
    assert [row["merchant_key"] for row in got["recurring"]] == ["hep"]
    assert got["recurring"][0]["last_seen"] == "2026-09-11"

"""Putovanja i projekti: the range offers the trip's spending, home costs stay out, marks win."""

from finance_tracker.events import members, summary
from tests.test_app_snapshot import txn

VIS = {"event_id": "e1", "name": "Vis", "date_from": "2026-08-01", "date_to": "2026-08-03"}


def _rows() -> list[dict]:
    return [
        txn("ferry", "2026-08-01", -40.0, "travel", merchant="jadrolinija"),
        txn("dinner", "2026-08-02", -60.0, "dining", merchant="konoba"),
        txn("spotify", "2026-08-02", -6.99, "subscriptions", merchant="spotify"),
        txn("gym", "2026-08-03", -26.0, "health", merchant="gyms4you"),
        txn("pay", "2026-08-02", 2000.0, "income", income=2000.0),
        txn("move", "2026-08-02", -500.0, "transfers", transfer=True),
        txn("flight", "2026-06-10", -120.0, "travel", merchant="croatia"),
        txn("after", "2026-08-04", -10.0, "groceries"),
    ]


def test_the_range_offers_the_trip_and_leaves_home_out():
    rows = members(VIS, _rows(), {}, recurring={"gyms4you"})
    by_id = {r["transaction_id"]: r["included"] for r in rows}
    assert by_id == {"ferry": True, "dinner": True, "spotify": False, "gym": False}


def test_marks_untick_in_range_and_add_from_outside():
    rows = members(VIS, _rows(), {"dinner": False, "flight": True, "spotify": True}, {"gyms4you"})
    s = summary(VIS, rows)
    assert (s["total"], s["count"]) == (40.0 + 120.0 + 6.99, 3)
    assert s["categories"][0] == {"category_id": "travel", "name": "travel", "total": 160.0}
    assert [d["total"] for d in s["days"]] == [40.0, 6.99, 0.0]
    assert s["per_day"] == round(166.99 / 3, 2)

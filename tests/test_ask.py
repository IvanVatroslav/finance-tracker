"""Pitaj svoje podatke: the model's pick is checked before anything runs, the answers use the
screens' definition of spending, and nothing but names leaves for the model."""

import json
from datetime import date

from finance_tracker.ask.questions import (
    SCHEMA,
    Plan,
    answer,
    ask,
    merchant_names,
    prompt_text,
    spending_categories,
    to_plan,
)
from finance_tracker.llm import gemini_schema

TODAY = date(2026, 9, 22)
CATEGORIES = [
    {
        "category_id": "dining",
        "name": "Restorani i kafići",
        "is_transfer": False,
        "is_income": False,
    },
    {"category_id": "groceries", "name": "Namirnice", "is_transfer": False, "is_income": False},
    {"category_id": "people", "name": "Osobe", "is_transfer": False, "is_income": False},
    {"category_id": "income", "name": "Prihodi", "is_transfer": False, "is_income": True},
    {"category_id": "investments", "name": "Ulaganja", "is_transfer": True, "is_income": False},
]


def txn(
    day, spend, category="groceries", merchant="lidl", *, refund=0.0, transfer=False, person=False
):
    return {
        "transaction_id": f"{day}-{merchant}-{spend}",
        "booking_date": day,
        "category_id": category,
        "merchant_key": merchant,
        "merchant_display": merchant.title(),
        "is_transfer": transfer,
        "is_person": person,
        "spend": spend,
        "refund": refund,
        "spend_net": spend - refund,
    }


ROWS = [
    txn("2026-09-20", 40.0),
    txn("2026-09-18", 3.4, "dining", "kava_bar"),
    txn("2026-09-10", 0.0, refund=10.0),
    txn("2026-09-05", 500.0, "investments", "trading212", transfer=True),
    txn("2026-09-03", 60.0, "people", "ana_horvat", person=True),
    txn("2026-08-14", 120.0),
    txn("2026-08-02", 2.9, "dining", "kava_bar"),
]


def raw(**over):
    base = {
        "query": "spend",
        "category_id": "",
        "merchant_key": "",
        "date_from": "2026-09-01",
        "date_to": "2026-09-22",
        "compare_from": "",
        "compare_to": "",
        "group_by": "",
        "limit": 0,
    }
    return {**base, **over}


KNOWN_C, KNOWN_M = {"dining", "groceries"}, {"lidl", "kava_bar"}


def test_prompt_is_versioned_and_the_schema_suits_gemini():
    assert prompt_text()[1] == "v1"
    g = gemini_schema(SCHEMA)
    assert g["type"] == "OBJECT" and g["properties"]["limit"]["type"] == "INTEGER"


def test_a_valid_pick_becomes_a_plan():
    p = to_plan(raw(category_id="dining"), KNOWN_C, KNOWN_M, TODAY)
    assert p == Plan("spend", date(2026, 9, 1), date(2026, 9, 22), category_id="dining")


def test_every_bad_pick_is_ne_znam():
    bad = [
        raw(query="none"),
        raw(query="income"),
        raw(category_id="casino"),  # not the user's category
        raw(merchant_key="ana_horvat"),  # a person is never in the list
        raw(category_id="dining", merchant_key="lidl"),
        raw(date_from="rujan"),
        raw(date_from="2026-09-22", date_to="2026-09-01"),
        raw(date_from="2026-10-01", date_to="2026-10-31"),  # starts in the future
        raw(date_from="2020-01-01"),  # longer than three years
        raw(query="compare"),  # no second period
        raw(query="top", group_by="day"),
    ]
    assert [to_plan(r, KNOWN_C, KNOWN_M, TODAY) for r in bad] == [None] * len(bad)


def test_a_running_month_compares_with_the_same_days():
    p = to_plan(
        raw(query="compare", compare_from="2026-08-01", compare_to="2026-08-31"),
        KNOWN_C,
        KNOWN_M,
        TODAY,
    )
    assert (p.compare_from, p.compare_to) == (date(2026, 8, 1), date(2026, 8, 22))
    # a finished period keeps what was asked
    p = to_plan(
        raw(
            query="compare",
            date_from="2026-08-01",
            date_to="2026-08-31",
            compare_from="2026-07-01",
            compare_to="2026-07-31",
        ),
        KNOWN_C,
        KNOWN_M,
        TODAY,
    )
    assert p.compare_to == date(2026, 7, 31)


def test_limits_are_clamped_and_top_by_category_drops_the_filter():
    p = to_plan(raw(query="largest", limit=50), KNOWN_C, KNOWN_M, TODAY)
    assert p.limit == 10
    p = to_plan(
        raw(query="top", group_by="category", category_id="dining"), KNOWN_C, KNOWN_M, TODAY
    )
    assert p.limit == 5 and p.category_id is None


def test_only_spending_categories_and_businesses_are_sent():
    assert spending_categories(CATEGORIES) == {
        "dining": "Restorani i kafići",
        "groceries": "Namirnice",
    }
    assert merchant_names(ROWS) == {"lidl": "Lidl", "kava_bar": "Kava_Bar"}


def test_spend_is_net_of_refunds_and_never_counts_transfers():
    p = Plan("spend", date(2026, 9, 1), date(2026, 9, 22))
    got = answer(p, ROWS, {})
    assert got["total"] == 93.4  # 40 + 3.40 - 10 refund + 60, the transfer left out
    assert got["count"] == 3
    assert [t["merchant_key"] for t in got["transactions"]] == [
        "lidl",
        "kava_bar",
        "lidl",
        "ana_horvat",
    ]
    p = Plan("spend", date(2026, 8, 1), date(2026, 9, 22), merchant_key="kava_bar")
    assert answer(p, ROWS, {})["total"] == 6.3


def test_compare_top_and_largest():
    p = Plan(
        "compare",
        date(2026, 9, 1),
        date(2026, 9, 30),
        category_id="groceries",
        compare_from=date(2026, 8, 1),
        compare_to=date(2026, 8, 31),
    )
    assert answer(p, ROWS, {}) == {
        "kind": "compare",
        "total": 30.0,
        "compare_total": 120.0,
        "delta": -90.0,
    }
    p = Plan("top", date(2026, 8, 1), date(2026, 9, 30), group_by="merchant", limit=5)
    rows = answer(p, ROWS, {})["rows"]
    assert [r["key"] for r in rows] == ["lidl", "kava_bar"]  # the person is not a merchant
    p = Plan("top", date(2026, 9, 1), date(2026, 9, 30), group_by="category", limit=5)
    got = answer(p, ROWS, {"people": "Osobe", "groceries": "Namirnice"})["rows"]
    assert [(r["label"], r["total"]) for r in got] == [
        ("Osobe", 60.0),
        ("Namirnice", 30.0),
        ("dining", 3.4),
    ]
    p = Plan("largest", date(2026, 8, 1), date(2026, 9, 30), limit=2)
    assert [t["spend"] for t in answer(p, ROWS, {})["transactions"]] == [120.0, 60.0]


def test_the_model_sees_names_and_dates_never_amounts():
    seen = {}

    def complete(system, user):
        seen["user"] = user
        return json.dumps(raw(merchant_key="kava_bar"))

    out, version = ask("koliko na kavu ovaj mjesec", ROWS, CATEGORIES, TODAY, complete)
    assert version == "v1"
    assert out["plan"]["subject"] == "Kava_Bar" and out["answer"]["total"] == 3.4
    assert "kava_bar: Kava_Bar" in seen["user"] and "dining: Restorani i kafići" in seen["user"]
    for secret in ("3.4", "40.0", "120", "ana_horvat", "Osobe", "trading212"):
        assert secret not in seen["user"]


def test_no_fit_is_an_empty_answer():
    out, _ = ask(
        "koliko zarađujem", ROWS, CATEGORIES, TODAY, lambda s, u: json.dumps(raw(query="none"))
    )
    assert out == {"plan": None, "answer": None}

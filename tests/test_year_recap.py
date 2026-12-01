"""Godišnji pregled: the facts are the screens' numbers, a running year compares with the same
days a year before, and a sentence with a number that is not in the facts is refused."""

import json
from datetime import date

import pytest

from finance_tracker.jobs.recap_year import write
from finance_tracker.recap.number_check import unknown_numbers
from finance_tracker.recap.year_cards import CARD_KEYS, cards, eur
from finance_tracker.recap.year_facts import year_facts

TODAY = date(2026, 9, 23)


def t(
    day, spend=0.0, income=0.0, category="groceries", merchant="lidl", person=False, transfer=False
):
    return {
        "booking_date": day,
        "category_id": category,
        "category_name": {"groceries": "Namirnice", "dining": "Restorani i kafići"}.get(
            category, category
        ),
        "merchant_key": merchant,
        "merchant_display": merchant.title(),
        "is_person": person,
        "is_transfer": transfer,
        "spend": spend,
        "spend_net": spend,
        "income": income,
    }


TXNS = [
    t("2026-01-05", income=2000.0, category="income", merchant="employer"),
    t("2026-01-10", 300.0),
    t("2026-02-10", 900.0, category="dining", merchant="pedro"),
    t("2026-09-20", 50.0),  # the running month: counted, but never "the most expensive month"
    t("2026-09-21", 5000.0, category="investments", transfer=True),
    t("2026-03-01", 40.0, category="people", merchant="ana", person=True),
    t("2025-01-15", 200.0),
    t("2025-02-10", 100.0, category="dining", merchant="pedro"),
    t("2025-12-30", 999.0),  # after 23 September: outside the same-days comparison
    t("2025-01-05", income=1500.0, category="income", merchant="employer"),
]
BAL = {"2025-12": 10000.0, "2026-08": 12345.6}


def test_the_running_year_against_the_same_days_last_year():
    f = year_facts(TXNS, BAL, 2026, TODAY)
    assert not f["complete"] and f["through"] == "2026-09-23"
    assert f["totals"] == {
        "spend": 1290,
        "income": 2000,
        "saved": 710,
        "savings_rate_pct": 36,
        "one_off": 0,
        "saved_without_one_off": 710,
    }
    assert f["prev_totals"]["spend"] == 300  # 30 December is not part of it
    assert f["months"]["most_expensive"] == {"month": "veljača", "spend": 900}
    assert [m["name"] for m in f["merchants"]] == ["Pedro", "Lidl"]  # the person is not a merchant
    assert f["changes"]["up"][0] == {"name": "Restorani i kafići", "change": 800}
    assert f["balance"] == {"start": 10000, "end": 12346, "change": 2346}


def test_no_january_the_year_before_means_no_comparison():
    f = year_facts([r for r in TXNS if r["booking_date"] >= "2026"], BAL, 2026, TODAY)
    assert f["prev_totals"] is None and f["changes"] == {"up": [], "down": []}


def test_every_card_has_a_frame():
    frame = cards(year_facts(TXNS, BAL, 2026, TODAY))
    assert [c["key"] for c in frame] == list(CARD_KEYS)
    assert frame[0]["figure"] == "1.290 € potrošeno"
    assert frame[1]["rows"] == [["2025., iste dane", "1.200 €"]]


def test_numbers_must_come_from_the_facts():
    f = year_facts(TXNS, BAL, 2026, TODAY)
    assert unknown_numbers("Potrošio si 1.290 € do 23. 9. 2026., a lani 300 €.", f) == []
    assert unknown_numbers("To je 4.321 € manje nego 2019.", f) == ["4.321", "2019"]


def test_a_made_up_number_is_sent_back_once_then_refused():
    f = year_facts(TXNS, BAL, 2026, TODAY)
    frame = cards(f)
    good = json.dumps({"cards": [{"key": k, "text": "Mirna godina."} for k in CARD_KEYS]})
    bad = json.dumps({"cards": [{"key": k, "text": "Uštedio si 99.999 €."} for k in CARD_KEYS]})
    answers = iter([bad, good])
    asked = []

    def complete(user):
        asked.append(user)
        return next(answers)

    got = write(f, frame, complete)
    assert got[0]["text"] == "Mirna godina." and "99.999" in asked[1]
    with pytest.raises(RuntimeError):
        write(f, frame, lambda user: bad)


def test_a_one_off_is_its_own_row_and_out_of_the_comparisons():
    car = {**t("2025-07-18", 15300.0, category="transport", merchant="doluno"), "is_one_off": True}
    f = year_facts([*TXNS, car], BAL, 2026, TODAY)
    assert f["prev_totals"]["one_off"] == 15300
    assert f["prev_totals"]["saved_without_one_off"] == f["prev_totals"]["saved"] + 15300
    assert all(c["name"] != "transport" for c in f["changes"]["down"])
    prev = year_facts([*TXNS, car], BAL, 2025, date(2026, 1, 5))
    assert prev["one_offs"] == [{"name": "Doluno", "spend": 15300}]
    assert prev["months"]["most_expensive"]["month"] != "srpanj"
    frame = {c["key"]: c for c in cards(prev)}
    assert ["jednokratno: Doluno", eur(15300)] in frame["ukratko"]["rows"]

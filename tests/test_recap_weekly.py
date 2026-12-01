"""The weekly verdict: the rule decides from regular spend against the median week, a short
history gives no verdict, persons are never named, and a sentence with a foreign number is refused."""

import json
from datetime import date, timedelta

import pytest

from finance_tracker.jobs.recap_weekly import PROMPT_PATH, allowed_numbers, write_sentence
from finance_tracker.recap.compose import prompt_text
from finance_tracker.recap.weekly import (
    CHILL,
    OVER,
    USUAL,
    last_week,
    verdict,
    week_start,
    weekly_facts,
)

WEEK = date(2026, 10, 12)  # Monday


def t(
    day, spend, category="groceries", merchant="lidl", person=False, transfer=False, one_off=False
):
    return {
        "booking_date": day.isoformat(),
        "category_id": category,
        "category_name": {"groceries": "Namirnice", "dining": "Restorani i kafići"}.get(
            category, category
        ),
        "merchant_display": merchant.title(),
        "is_person": person,
        "is_transfer": transfer,
        "is_one_off": one_off,
        "spend_net": spend,
    }


def history(weeks=8, per_week=300.0):
    """`weeks` whole weeks before WEEK, one grocery run each."""
    return [
        t(WEEK - timedelta(days=7 * back) + timedelta(days=2), per_week)
        for back in range(1, weeks + 1)
    ]


def test_week_helpers():
    assert week_start(date(2026, 10, 18)) == WEEK  # a Sunday belongs to its Monday
    assert week_start(WEEK) == WEEK
    assert last_week(date(2026, 10, 19)) == WEEK  # Monday morning: the week that just ended
    assert last_week(date(2026, 10, 18)) == date(2026, 10, 5)


def test_verdict_thresholds():
    assert verdict(254, 300) == CHILL
    assert verdict(255, 300) == USUAL
    assert verdict(345, 300) == USUAL
    assert verdict(346, 300) == OVER


def test_facts_compare_the_week_with_the_median_of_the_weeks_before():
    txns = history() + [t(WEEK, 120.0), t(WEEK + timedelta(days=3), 500.0, "dining", "pedro")]
    facts = weekly_facts(txns, WEEK)
    assert facts["spend"] == 620 and facts["baseline"] == 300 and facts["delta"] == 320
    assert facts["verdict"] == OVER and facts["baseline_weeks"] == 8
    assert facts["top_category"] == {"name": "Restorani i kafići", "spend": 500}
    assert facts["largest"] == {"merchant": "Pedro", "amount": 500, "date": "2026-10-15"}
    assert facts["week_start"] == "2026-10-12" and facts["week_end"] == "2026-10-18"


def test_one_offs_transfers_investments_and_people_do_not_count():
    txns = history() + [
        t(WEEK, 100.0),
        t(WEEK, 2000.0, one_off=True),
        t(WEEK, 900.0, "investments", "t212", transfer=True),
        t(WEEK, 400.0, "people", "ana", person=True),
        t(WEEK, 50.0, "transfers", "revolut"),
    ]
    facts = weekly_facts(txns, WEEK)
    assert facts["spend"] == 100 and facts["verdict"] == CHILL
    assert facts["largest"]["merchant"] == "Lidl"


def test_a_payment_to_a_person_counts_but_is_never_named():
    # categorised as dining by hand, so it is spending; the person stays out of the sentence
    txns = history() + [
        t(WEEK, 10.0, "dining", "kava"),
        t(WEEK, 900.0, "dining", "ana", person=True),
    ]
    facts = weekly_facts(txns, WEEK)
    assert facts["spend"] == 910 and facts["verdict"] == OVER
    assert facts["top_category"] == {"name": "Restorani i kafići", "spend": 910}
    assert facts["largest"] is None


def test_too_little_history_means_no_verdict():
    assert weekly_facts(history(weeks=3) + [t(WEEK, 100.0)], WEEK) is None
    assert weekly_facts(history(weeks=4) + [t(WEEK, 100.0)], WEEK)["baseline_weeks"] == 4
    assert weekly_facts([], WEEK) is None


def test_empty_baseline_weeks_count_as_zero_once_the_history_started():
    # four weeks of history, spending in two of them: the median of (300, 0, 0, 300) is 150
    txns = [t(WEEK - timedelta(days=28), 300.0), t(WEEK - timedelta(days=7), 300.0), t(WEEK, 100.0)]
    facts = weekly_facts(txns, WEEK)
    assert facts["baseline_weeks"] == 4 and facts["baseline"] == 150 and facts["verdict"] == CHILL


def test_the_prompt_has_a_version_and_asks_for_json():
    text, version = prompt_text(PROMPT_PATH)
    assert version.startswith("w") and '"sentence"' in text


FACTS = {
    "week_start": "2026-10-12",
    "week_end": "2026-10-18",
    "spend": 620,
    "baseline": 300,
    "delta": 320,
    "baseline_weeks": 8,
    "verdict": "over",
    "top_category": {"name": "Restorani i kafići", "spend": 500},
    "largest": {"merchant": "Pedro", "amount": 500, "date": "2026-10-15"},
}


def test_dates_of_the_week_are_allowed_numbers():
    assert allowed_numbers(FACTS) == {"12", "18", "10"}


def test_a_sentence_with_a_foreign_number_is_sent_back_once():
    answers = iter(
        [
            json.dumps(
                {
                    "sentence": "Potrošio si 620 €, 320 € više nego inače, pola toga 250 € u restoranima."
                }
            ),
            json.dumps(
                {
                    "sentence": "Potrošio si 620 €, 320 € više nego inače, od toga 500 € u restoranima."
                }
            ),
        ]
    )
    asked = []

    def complete(user):
        asked.append(user)
        return next(answers)

    sentence = write_sentence(FACTS, complete)
    assert sentence.startswith("Potrošio si 620 €") and len(asked) == 2
    assert "250" in asked[1]  # the retry names the number that was refused


def test_two_bad_sentences_fail_loud():
    with pytest.raises(RuntimeError):
        write_sentence(FACTS, lambda user: json.dumps({"sentence": "Oko 999 € ovaj tjedan."}))
    with pytest.raises(RuntimeError):
        write_sentence(FACTS, lambda user: json.dumps({"sentence": ""}))

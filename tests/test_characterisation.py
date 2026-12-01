"""Characterisation of the aggregation functions split for complexity (2026-09-23): their output
over seeded invented rows, recorded from the code before the split. A change here is a change of
behaviour; FT_REGEN_GOLDEN=1 rewrites the record after an intended one."""

from __future__ import annotations

import json
import os
import random
from datetime import date, timedelta
from pathlib import Path

import pytest

from finance_tracker.app.store.analysis import AnalysisRequest, compute_analysis
from finance_tracker.app.store.monthly import compute_monthly
from finance_tracker.app.store.signals import compute_signals
from finance_tracker.ask.questions import to_plan
from finance_tracker.jobs.recap_eval import SECTIONS, checks
from tests.fixtures import dev_data

GOLDEN = Path(__file__).parent / "fixtures" / "characterisation.json"
SEEDS = range(12)
MERCHANTS = [
    ("lidl", "groceries"),
    ("konzum", "groceries"),
    ("glovo", "dining"),
    ("spotify", "subscriptions"),
    ("ina", "fuel"),
    ("ikea", "shopping"),
    ("prt", "other"),
    ("t212", "investments"),
    ("own", "transfers"),
    ("ana", "people"),
    ("hep", "utilities"),
    (None, "other"),
]


def _row(rng: random.Random, i: int, day: date) -> dict:
    merchant, category = rng.choice(MERCHANTS)
    if rng.random() < 0.05:
        merchant, category = f"new{i}", "shopping"
    transfer = category == "transfers" or rng.random() < 0.03
    kind = rng.random()
    amount = round(rng.choice([-30.0, -20.0, -6.99, -250.0]) if kind < 0.2 else 0.0, 2)
    if not amount:
        amount = round(-rng.uniform(1, 400), 2) if kind < 0.85 else round(rng.uniform(5, 2500), 2)
    refund = round(amount, 2) if amount > 0 and rng.random() < 0.4 else 0.0
    income = amount if amount > 0 and not refund else 0.0
    spend = -amount if amount < 0 and not transfer else 0.0
    return {
        "transaction_id": f"t{i}",
        "account_id": rng.choice(["a1", "a2"]),
        "booking_date": day.isoformat() + rng.choice(["", "T10:00:00"]),
        "amount": amount,
        "status": "pending" if rng.random() < 0.05 else "booked",
        "counterparty_name": (merchant or "nepoznat").upper(),
        "counterparty_name_norm": (merchant or "").upper() or None,
        "merchant_key": merchant,
        "merchant_display": merchant.title() if merchant else None,
        "remittance_info": None,
        "category_id": category,
        "category_name": category.title(),
        "category_source": "rule",
        "suggested_category_id": None,
        "is_transfer": transfer,
        "is_internal_transfer": transfer and rng.random() < 0.5,
        "is_refund": refund > 0,
        "is_one_off": spend > 200 and rng.random() < 0.3,
        "is_person": category == "people",
        "spend": spend,
        "refund": refund,
        "income": income,
        "spend_net": spend - refund,
        "month": day.replace(day=1).isoformat(),
    }


def _rows(seed: int, today: date, count: int = 90) -> list[dict]:
    """Newest first, as the snapshot holds them; a few charged twice a day or two apart."""
    rng = random.Random(seed)
    days = sorted((today - timedelta(days=rng.randint(0, 240)) for _ in range(count)), reverse=True)
    rows = [_row(rng, i, d) for i, d in enumerate(days)]
    for r in rng.sample(rows, 6):
        twin = dict(r, transaction_id=r["transaction_id"] + "b")
        day = date.fromisoformat(r["booking_date"][:10]) + timedelta(days=rng.choice([0, 1, 2, 3]))
        twin["booking_date"], twin["month"] = day.isoformat(), day.replace(day=1).isoformat()
        rows.append(twin)
    return sorted(rows, key=lambda r: r["booking_date"][:10], reverse=True)


def _recurring(seed: int) -> list[dict]:
    rng = random.Random(seed + 1000)
    return [
        {
            "merchant_key": m,
            "expected_amount": rng.choice([6.99, 20.0, 30.0, 45.5, 250.0]),
            "months_present": rng.randint(2, 8),
        }
        for m, _ in MERCHANTS
        if m and rng.random() < 0.6
    ]


def _today(seed: int) -> date:
    return date(2026, 9, 21) - timedelta(days=seed * 17)


def signals_cases() -> list:
    return [compute_signals(_rows(s, _today(s)), _recurring(s), _today(s)) for s in SEEDS]


def analysis_cases() -> list:
    out = []
    for s in SEEDS[:2]:
        today = _today(s)
        rows = _rows(s, today)
        first = today.replace(day=1)
        spans = [
            (first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1), today),
            (first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1), None),
            ((first - timedelta(days=70)).replace(day=1), first - timedelta(days=1), today),
            (today - timedelta(days=40), today, today),
            (first, today, today),
        ]
        for date_from, date_to, day in spans:
            for granularity in ("day", "week", "month"):
                for group_by in ("category", "merchant", "account"):
                    out.append(
                        compute_analysis(
                            rows,
                            AnalysisRequest(
                                date_from=date_from,
                                date_to=date_to,
                                granularity=granularity,
                                group_by=group_by,
                                top=3 + s,
                            ),
                            today=day,
                        )
                    )
    return out


def monthly_cases() -> list:
    names = {"groceries": "Namirnice", "dining": "Restorani"}
    out = [compute_monthly([], names), compute_monthly([], None)]
    for s in SEEDS[:3]:
        out.append(compute_monthly(_rows(s, _today(s)), names if s % 2 else None))
    return out


def plan_cases() -> list:
    rng = random.Random(7)
    today = date(2026, 9, 22)
    dates = ["", "x", "2026-09-01", "2026-09-22", "2026-09-30", "2026-08-01", "2026-08-31",
             "2026-10-05", "2023-01-01", "2026-09-10", 20260901, None]  # fmt: skip
    valid = ["2026-09-01", "2026-09-22", "2026-09-30", "2026-08-01", "2026-08-31", "2026-09-10"]
    out = []
    for i in range(2000):
        pool = valid if i % 2 else dates
        raw = {
            "query": rng.choice(["spend", "compare", "top", "largest", "none", None, "sum"]),
            "category_id": rng.choice(["", None, "dining", "groceries", "people"]),
            "merchant_key": rng.choice(["", None, "lidl", "kava_bar", "unknown"]),
            "date_from": rng.choice(pool),
            "date_to": rng.choice(pool),
            "compare_from": rng.choice(pool),
            "compare_to": rng.choice(pool),
            "group_by": rng.choice(["", None, "category", "merchant", "account"]),
            "limit": rng.choice([0, 1, 3, 10, 50, -2, "5", None, 2.5]),
        }
        plan = to_plan(raw, {"dining", "groceries"}, {"lidl", "kava_bar"}, today)
        out.append(plan.as_dict() if plan else None)
    return out


def checks_cases() -> list:
    rng = random.Random(3)
    snippets = [
        *SECTIONS,
        "## Treba pogledati",
        "86% više",
        "86 % više",
        "2.106,45 €",
        "2.106 €",
        "2026-09-01",
        "TL;DR",
        "u kategoriji Osobe Ana Kovač",
        "- Osobe: 40 €",
        "potrošeno na Namirnice",
        "na Gorivo i na Kupovina",
        "- isto kao prošli mjesec",
        "- isto kao prošli mjesec",
        "- isto kao prošli mjesec",
        "- nešto drugo",
    ]
    out = []
    for _ in range(80):
        md = "\n".join(rng.sample(snippets, rng.randint(0, len(snippets))))
        out.append(checks(md, {"uncategorized": {"count": rng.choice([0, 3])}}))
    return out


def dev_data_cases() -> list:
    out = []
    for today in (date(2026, 9, 23), date(2028, 2, 29)):
        rows = dev_data.transactions(today)
        out.append([{k: v for k, v in r.items() if k != "ingested_at"} for r in rows])
    return out


CASES = {
    "compute_signals": signals_cases,
    "compute_analysis": analysis_cases,
    "compute_monthly": monthly_cases,
    "to_plan": plan_cases,
    "checks": checks_cases,
    "dev_data.transactions": dev_data_cases,
}


@pytest.mark.parametrize("name", CASES)
def test_output_matches_the_record(name):
    current = json.loads(json.dumps(CASES[name]()))
    recorded = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}
    if os.environ.get("FT_REGEN_GOLDEN") == "1":
        recorded[name] = current
        GOLDEN.write_text(json.dumps(recorded, sort_keys=True), encoding="utf-8", newline="\n")
    assert current == recorded[name]

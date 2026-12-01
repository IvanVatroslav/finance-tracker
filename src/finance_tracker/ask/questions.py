"""Pitaj svoje podatke (BACKLOG "Where the app goes next" 1). A question becomes one call of a
fixed query over the user's own marts rows, the same rows every screen reads. The model only
picks the query and its arguments from the question and the category and merchant names
(businesses, never people); it never sees an amount, and every argument is checked here before
anything runs. No fit, or an argument that does not check out, is "ne znam", never a guess."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from finance_tracker.amounts import to_float
from finance_tracker.llm import parse_json

PROMPT_PATH = Path(__file__).resolve().parent / "prompt.md"
DEFAULT_MODEL = "gemini-2.5-flash"
QUERIES = ("spend", "compare", "top", "largest")
MAX_SPAN_DAYS = 3 * 366
MAX_TRANSACTIONS = 50
MAX_MERCHANTS = 400

_TEXT = {"type": "string"}
SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "enum": [*QUERIES, "none"]},
        "category_id": _TEXT,
        "merchant_key": _TEXT,
        "date_from": _TEXT,
        "date_to": _TEXT,
        "compare_from": _TEXT,
        "compare_to": _TEXT,
        "group_by": _TEXT,
        "limit": {"type": "integer"},
    },
    "required": [
        "query",
        "category_id",
        "merchant_key",
        "date_from",
        "date_to",
        "compare_from",
        "compare_to",
        "group_by",
        "limit",
    ],
}


@dataclass(frozen=True)
class Plan:
    query: str
    date_from: date
    date_to: date
    category_id: str | None = None
    merchant_key: str | None = None
    compare_from: date | None = None
    compare_to: date | None = None
    group_by: str | None = None
    limit: int = 0

    def as_dict(self) -> dict:
        return {k: v.isoformat() if isinstance(v, date) else v for k, v in self.__dict__.items()}


def prompt_text() -> tuple[str, str]:
    """(prompt body, prompt_version); the version is in line 1."""
    text = PROMPT_PATH.read_text(encoding="utf-8")
    match = re.search(r"prompt_version:\s*(\S+)", text.splitlines()[0])
    if not match:
        raise RuntimeError("ask/prompt.md must carry prompt_version in line 1")
    return text, match.group(1)


def spending_categories(categories: list[dict]) -> dict[str, str]:
    """category_id -> name of what can be asked about: no transfers, no income, and not Osobe,
    because a question about a person is not answered."""
    return {
        category["category_id"]: category["name"]
        for category in categories
        if not category["is_transfer"]
        and not category["is_income"]
        and category["category_id"] != "people"
    }


def merchant_names(txns: list[dict]) -> dict[str, str]:
    """merchant_key -> display name of the businesses the user paid, most frequent first.
    A private person (is_person) never leaves BigQuery (SPEC D6, same rule as categorize)."""
    counts: dict[str, int] = {}
    names: dict[str, str] = {}
    for txn in txns:
        merchant_key = txn.get("merchant_key")
        if (
            not merchant_key
            or txn.get("is_person")
            or txn["is_transfer"]
            or to_float(txn["spend"]) <= 0
        ):
            continue
        counts[merchant_key] = counts.get(merchant_key, 0) + 1
        names.setdefault(merchant_key, txn.get("merchant_display") or merchant_key)
    top = sorted(counts, key=lambda merchant_key: -counts[merchant_key])[:MAX_MERCHANTS]
    return {merchant_key: names[merchant_key] for merchant_key in top}


def user_message(
    question: str, categories: dict[str, str], merchants: dict[str, str], today: date
) -> str:
    return "\n".join(
        [
            f"TODAY: {today.isoformat()} ({today.strftime('%A')})",
            "",
            "CATEGORIES (id: name):",
            *(f"{k}: {v}" for k, v in categories.items()),
            "",
            "MERCHANTS (key: name):",
            *(f"{k}: {v}" for k, v in merchants.items()),
            "",
            f"QUESTION: {question.strip()}",
        ]
    )


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _span(date_from: date | None, date_to: date | None, today: date) -> bool:
    if date_from is None or date_to is None:
        return False
    return (
        date_from <= date_to and date_from <= today and (date_to - date_from).days <= MAX_SPAN_DAYS
    )


def _checked_filters(
    raw: dict, categories: set[str], merchants: set[str]
) -> tuple[str | None, str | None] | None:
    """(category, merchant) when both are known names and not both set; None otherwise."""
    category = raw.get("category_id") or None
    merchant = raw.get("merchant_key") or None
    if category and category not in categories:
        return None
    if merchant and merchant not in merchants:
        return None
    if category and merchant:
        return None
    return category, merchant


def _compare_span(
    raw: dict, date_from: date, date_to: date, today: date
) -> tuple[date, date] | None:
    compare_from, compare_to = _day(raw.get("compare_from")), _day(raw.get("compare_to"))
    if not _span(compare_from, compare_to, today):
        return None
    # a period still running compares with the same number of days, as Pregled does
    # (1.-22. 9. against 1.-22. 8.); the model does not do it reliably, so it is done here
    if date_to >= today and (compare_to - compare_from) > (date_to - date_from):
        compare_to = compare_from + (min(date_to, today) - date_from)
    return compare_from, compare_to


def _limit(raw: dict) -> int:
    requested = raw.get("limit")
    return min(max(requested, 1), 10) if isinstance(requested, int) and requested > 0 else 5


def to_plan(raw: dict, categories: set[str], merchants: set[str], today: date) -> Plan | None:
    """The model's pick, checked: a known query, known names, real dates. None = "ne znam"."""
    query = raw.get("query")
    if query not in QUERIES:
        return None
    filters = _checked_filters(raw, categories, merchants)
    if filters is None:
        return None
    category, merchant = filters
    date_from, date_to = _day(raw.get("date_from")), _day(raw.get("date_to"))
    if not _span(date_from, date_to, today):
        return None
    compare_from = compare_to = group_by = None
    if query == "compare":
        compare = _compare_span(raw, date_from, date_to, today)
        if compare is None:
            return None
        compare_from, compare_to = compare
    if query == "top":
        group_by = raw.get("group_by")
        if group_by not in ("category", "merchant"):
            return None
        if group_by == "category" or merchant:
            category = merchant = None  # a top list ranks everything, or merchants in a category
    limit = _limit(raw) if query in ("top", "largest") else 0
    return Plan(
        query, date_from, date_to, category, merchant, compare_from, compare_to, group_by, limit
    )


def _rows(txns: list[dict], plan: Plan, date_from: date, date_to: date) -> list[dict]:
    from_iso, to_iso = date_from.isoformat(), date_to.isoformat()
    return [
        txn
        for txn in txns
        if from_iso <= txn["booking_date"][:10] <= to_iso
        and not txn["is_transfer"]
        and (not plan.category_id or txn["category_id"] == plan.category_id)
        and (not plan.merchant_key or txn.get("merchant_key") == plan.merchant_key)
    ]


def _payments(rows: list[dict]) -> list[dict]:
    return [row for row in rows if to_float(row["spend"]) > 0 or to_float(row["refund"]) > 0]


def answer(plan: Plan, txns: list[dict], category_names: dict[str, str]) -> dict:
    """Spending only, net of refunds, transfers never count: the definition every screen uses."""
    rows = _rows(txns, plan, plan.date_from, plan.date_to)
    total = round(sum(to_float(row["spend_net"]) for row in rows), 2)
    if plan.query == "spend":
        return {
            "kind": "spend",
            "total": total,
            "count": sum(1 for row in rows if to_float(row["spend"]) > 0),
            "transactions": _payments(rows)[:MAX_TRANSACTIONS],
        }
    if plan.query == "compare":
        before = _rows(txns, plan, plan.compare_from, plan.compare_to)
        compare_total = round(sum(to_float(row["spend_net"]) for row in before), 2)
        return {
            "kind": "compare",
            "total": total,
            "compare_total": compare_total,
            "delta": round(total - compare_total, 2),
        }
    if plan.query == "top":
        groups: dict[str, dict] = {}
        for row in rows:
            if plan.group_by == "category":
                key, label = row["category_id"], category_names.get(row["category_id"])
            elif row.get("merchant_key") and not row.get("is_person"):
                key, label = row["merchant_key"], row.get("merchant_display")
            else:
                continue
            group = groups.setdefault(
                key, {"key": key, "label": label or key, "total": 0.0, "count": 0}
            )
            group["total"] += to_float(row["spend_net"])
            group["count"] += 1 if to_float(row["spend"]) > 0 else 0
        ranked = sorted(
            (group for group in groups.values() if group["total"] > 0),
            key=lambda group: -group["total"],
        )
        return {
            "kind": "top",
            "total": total,
            "rows": [
                {**group, "total": round(group["total"], 2)} for group in ranked[: plan.limit]
            ],
        }
    largest = sorted(
        (row for row in rows if to_float(row["spend"]) > 0), key=lambda row: -to_float(row["spend"])
    )
    return {"kind": "largest", "total": total, "transactions": largest[: plan.limit]}


def ask(
    question: str,
    txns: list[dict],
    categories: list[dict],
    today: date,
    complete: Callable[[str, str], str],
) -> tuple[dict, str]:
    """({"plan", "answer"}, prompt_version). `complete(system, user)` is the model call;
    `categories` is the caller's full list (seeded and own)."""
    askable = spending_categories(categories)
    merchants = merchant_names(txns)
    system, version = prompt_text()
    raw = parse_json(complete(system, user_message(question, askable, merchants, today)))
    plan = to_plan(raw, set(askable), set(merchants), today)
    if plan is None:
        return {"plan": None, "answer": None}, version
    if plan.category_id:
        subject = askable[plan.category_id]
    elif plan.merchant_key:
        subject = merchants[plan.merchant_key]
    else:
        subject = None
    names = {category["category_id"]: category["name"] for category in categories}
    return {
        "plan": {**plan.as_dict(), "subject": subject},
        "answer": answer(plan, txns, names),
    }, version

"""Keks Pay money a friend sends back for a bill the user paid (owner, 2026-09-22). The app
suggests which bill a Keks credit settles, the user confirms, and the credit then nets against
that bill's merchant and category instead of Osobe. Suggestions group credits by bill, so a
dinner paid for four is one tap, not three. Nothing is linked without the user's yes.

apply_settlements is the app's copy of the `settled` step in marts.transactions_enriched: a
confirmed link shows at once, before the transform job bakes it into the marts."""

from __future__ import annotations

import re
from datetime import date, timedelta

from finance_tracker.amounts import to_float

KEKS = "keks_person"
WINDOW_DAYS = 7  # friends pay back within a week of the bill, or it is not a settlement
MIN_BILL = 20.0
LOOKBACK_DAYS = 365
# where friends split a bill; any other bill only when the friend's note names the place
# (owner, 2026-09-22: "Klopa" landed on iHerb and a petrol station; delivery is out because
# "Glovo sam iskljucivo narucivao od sebe")
SOCIAL = {"dining", "entertainment", "travel"}
NOT_A_BILL = {"people", "transfers", "investments", "cash", "income"}
# a note is about the meal when it names food or drink; a note about anything else ("Cres",
# "Putovanje": a trip is not one bill) is never offered for a bill it does not name (owner)
_FOOD_STEMS = (
    "klop ruč ruc večer vecer doruč doruc marend hran pić pic piv kav cug pizz burek ćevap "
    "cevap sushi burger restoran gablec gablic žder zder janjetin roštilj rostilj kebab pite pita"
)
FOOD_WORDS = tuple(_FOOD_STEMS.split())


def _day(txn: dict) -> date:
    return date.fromisoformat(txn["booking_date"][:10])


def is_keks_credit(txn: dict) -> bool:
    """Money in through Keks Pay. Most rows carry the keks_person merchant; some arrive under the
    sender's own name, so the remittance text decides too (same test as the mart)."""
    if to_float(txn["amount"]) <= 0:
        return False
    return txn.get("merchant_key") == KEKS or bool(
        KEKS_TEXT.search(txn.get("remittance_info") or "")
    )


# the remittance text of a Keks transfer: 'KEKS PAY - <sender> šalje <recipient> za "<note>"'
# (the bank's casing and dash vary)
KEKS_TEXT = re.compile(
    r'keks pay\s*[-–]\s*(?P<sender>.+?)\s+šalje\s.*?(?:za\s*"(?P<note>.*)")?\s*$', re.IGNORECASE
)


def keks_sender(txn: dict) -> tuple[str | None, str | None]:
    """(who sent it, their note) from the remittance text; the counterparty is only the bank."""
    match = KEKS_TEXT.search(txn.get("remittance_info") or "")
    if not match:
        return None, None
    return match.group("sender").strip(), (match.group("note") or "").strip() or None


def _note_names(note: str | None, bill: dict) -> bool:
    """The friend's note names the place ("Pedrooo", "pite"): the strongest hint there is.
    Either side may carry extra letters, so a word of one inside the other counts."""
    note_text = (note or "").lower()
    display = (bill.get("merchant_display") or "").lower()
    note_words = re.findall(r"\w{4,}", note_text)
    place_words = [
        word for word in re.findall(r"\w{4,}", display) if word not in ("zagreb", "d.o.o")
    ]
    if any(word in display for word in note_words) or any(
        word in note_text for word in place_words
    ):
        return True
    # Croatian endings move ("Zvonce" for "Pri Zvoncu"): the same first five letters count
    stems = {word[:5] for word in place_words if len(word) >= 5}
    return any(word[:5] in stems for word in note_words if len(word) >= 5)


def _may_settle(note: str | None, bill: dict) -> bool:
    """A bill a credit may be offered for: one the note names, or a social bill when the note
    is empty or about food. "Cres" or "Putovanje" under a dinner is a trip, not the dinner."""
    if _note_names(note, bill):
        return True
    if bill["category_id"] not in SOCIAL:
        return False
    words = re.findall(r"\w{3,}", (note or "").lower())
    return not words or any(word.startswith(FOOD_WORDS) for word in words)


def apply_settlements(txns: list[dict], links: list[dict]) -> None:
    """In place: a credit linked to a bill takes the bill's merchant and category."""
    by_id = {txn["transaction_id"]: txn for txn in txns}
    for link in links:
        credit, bill = (
            by_id.get(link["credit_transaction_id"]),
            by_id.get(link["bill_transaction_id"]),
        )
        if credit is None or bill is None or to_float(credit["amount"]) <= 0:
            continue
        credit["merchant_key"] = bill["merchant_key"]
        credit["merchant_display"] = f"Vraćeno: {bill['merchant_display']}"
        credit["category_id"] = bill["category_id"]
        credit["category_source"] = "settlement"
        credit["is_person"] = False


def _bill_view(bill: dict) -> dict:
    return {
        "transaction_id": bill["transaction_id"],
        "booking_date": bill["booking_date"][:10],
        "merchant_display": bill.get("merchant_display"),
        "category_id": bill["category_id"],
        "spend": round(to_float(bill["spend"]), 2),
    }


def suggestions(txns: list[dict], links: list[dict], today: date) -> list[dict]:
    """Undecided Keks credits grouped under the bill each most likely settles, newest bill
    first: [{bill, credits, total}]. A credit with no bill in the week before it is left out
    (it stays in Osobe). A bill never collects more than it cost."""
    decided = {link["credit_transaction_id"] for link in links}
    since = today - timedelta(days=LOOKBACK_DAYS)
    credits = sorted(
        (
            txn
            for txn in txns
            if is_keks_credit(txn) and txn["transaction_id"] not in decided and _day(txn) >= since
        ),
        key=lambda txn: txn["booking_date"],
    )
    bills = [
        txn
        for txn in txns
        if to_float(txn["amount"]) < 0
        and not txn.get("is_transfer")
        and to_float(txn["spend"]) >= MIN_BILL
        and txn["category_id"] not in NOT_A_BILL
        and txn.get("merchant_key") != KEKS
        and _day(txn) >= since - timedelta(days=WINDOW_DAYS)
    ]
    by_id = {txn["transaction_id"]: txn for txn in txns}
    # what already came back for each bill, so a bill is never over-covered
    covered: dict[str, float] = {}
    for link in links:
        if link.get("bill_transaction_id") and link["credit_transaction_id"] in by_id:
            bill_id = link["bill_transaction_id"]
            covered[bill_id] = covered.get(bill_id, 0.0) + to_float(
                by_id[link["credit_transaction_id"]]["amount"]
            )
    groups: dict[str, dict] = {}
    for credit in credits:
        credit_day, amount = _day(credit), to_float(credit["amount"])
        sender, note = keks_sender(credit)
        fits = [
            bill
            for bill in bills
            if 0 <= (credit_day - _day(bill)).days <= WINDOW_DAYS
            and covered.get(bill["transaction_id"], 0.0) + amount < to_float(bill["spend"])
            and _may_settle(note, bill)
        ]
        if not fits:
            continue
        best = min(
            fits,
            key=lambda bill: (
                not _note_names(note, bill),
                (credit_day - _day(bill)).days,
                -to_float(bill["spend"]),
            ),
        )
        best_id = best["transaction_id"]
        covered[best_id] = covered.get(best_id, 0.0) + amount
        group = groups.setdefault(best_id, {"bill": _bill_view(best), "credits": [], "total": 0.0})
        group["credits"].append(
            {
                "transaction_id": credit["transaction_id"],
                "booking_date": credit["booking_date"][:10],
                "sender": sender,
                "note": note,
                "amount": round(amount, 2),
            }
        )
        group["total"] = round(group["total"] + amount, 2)
    return sorted(groups.values(), key=lambda group: group["bill"]["booking_date"], reverse=True)

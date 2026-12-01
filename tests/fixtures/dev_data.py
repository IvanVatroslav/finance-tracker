"""Invented data for the BDD journeys in financier-dev (owner 2026-09-23): one user, one PBZ-like
account, six months of ordinary life (salary, groceries, delivery, subscriptions, a broker) plus
the cases the journeys need: an unknown merchant to categorise, a big one-off, a trip. Nothing
here is real; names are common Croatian merchants or made up. Dates are relative to `today` so
the current month always has data."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta

from finance_tracker.app.auth import user_id_for
from finance_tracker.recap.weekly import last_week

EMAIL = "bdd@financier.test"
USER_ID = user_id_for(EMAIL)
ACCOUNT_UID = "dev-account-uid-1"
ACCOUNT_ID = "pbz-0001"


def _month_start(d: date, back: int) -> date:
    m = d.month - 1 - back
    return date(d.year + m // 12, m % 12 + 1, 1)


def _txn(day: date, amount: float, name: str, remittance: str = "", ref: str = "") -> dict:
    ref = ref or hashlib.sha1(f"{day}{amount}{name}{remittance}".encode()).hexdigest()[:16]
    normalized = {
        "user_id": USER_ID,
        "account_id": ACCOUNT_ID,
        "bank_id": "PBZ",
        "booking_date": day.isoformat(),
        "value_date": day.isoformat(),
        "amount": f"{amount:.2f}",
        "currency": "EUR",
        "status": "booked",
        "counterparty_name": name,
        "counterparty_iban": None,
        "remittance_info": remittance or None,
        "bank_transaction_code": None,
    }
    return {
        "account_uid": ACCOUNT_UID,
        "entry_reference": ref,
        # now, not the booking day: raw partitions expire after 90 days, as in prod
        "ingested_at": datetime.now(UTC).isoformat(),
        "payload": {"fixture": True},
        "normalized": normalized,
    }


# day of month -> (amount, counterparty[, remittance]); Lidl's amount varies with the day
MONTHLY = {
    1: (2500.00, "PLACA ACME D.O.O.", "Plaća za prošli mjesec"),
    5: (-200.00, "TRADING 212", "Uplata na investicijski račun"),
    6: (-27.90, "KONZUM PLUS D.O.O."),
    8: (-14.50, "GLOVOAPP ZAGREB"),
    11: (-38.20, "HEP ELEKTRA D.O.O."),  # recurring but not a plan (Neobično > Pretplate)
    12: (-58.00, "KONOBA MARE"),
    14: (-6.99, "SPOTIFY P1234"),
    15: (-14.50, "GLOVOAPP ZAGREB"),
    18: (-52.40, "INA BP ZAGREB"),
    20: (-27.90, "KONZUM PLUS D.O.O."),
    22: (-14.50, "GLOVOAPP ZAGREB"),
    26: (-19.00, "OBRT ZVONKO VL. Z. HORVAT"),  # no rule: Bez kategorije
    28: (-21.60, "ANTHROPIC CLAUDE.AI"),
}
LIDL_DAYS = (3, 10, 17, 24)


def _lidl(d: date) -> dict:
    return _txn(d, -(41.30 + d.day / 10), "LIDL HRVATSKA D.O.O. ZAGREB")


def _ordinary_day(d: date) -> list[dict]:
    if d.day in LIDL_DAYS:
        return [_lidl(d)]
    fixed = MONTHLY.get(d.day)
    return [_txn(d, *fixed)] if fixed else []


def _days_so_far(start: date, today: date) -> list[date]:
    """The days of start's month up to today."""
    days = [start + timedelta(days=i) for i in range(31)]
    return [d for d in days if d.month == start.month and d <= today]


def _special_cases(today: date) -> list[dict]:
    """A big one-off three months back, a dinner paid for friends this week (two of them paying
    back by Keks within days), and a weekend trip last month. On the first days of a month the
    dinner, the paybacks and one Lidl run are held inside it: the journeys need a current month
    with spend, a Lidl row and an open signal on any day."""
    month_start = _month_start(today, 0)
    car = _month_start(today, 3) + timedelta(days=9)
    out = [_txn(car, -9000.00, "AUTO KUCA MIKIC D.O.O.", "Kupnja rabljenog vozila")]
    if today.day < LIDL_DAYS[0]:
        out.append(_lidl(month_start))
    dinner = max(today - timedelta(days=3), month_start)
    out.append(_txn(dinner, -96.00, "RESTORAN PANORAMA ZAGREB"))
    for i, who in enumerate(("ANA", "MARKO")):
        out.append(
            _txn(
                min(dinner + timedelta(days=1), today),
                32.00,
                f"KEKS*{who}",
                f'KEKS PAY - {who} KOVAČ šalje BDD KORISNIK za "večera"',
                ref=f"keks-{i}",
            )
        )
    trip = _month_start(today, 1) + timedelta(days=15)
    for i, (amount, name) in enumerate(
        [(-35.00, "JADROLINIJA SPLIT"), (-64.00, "KONOBA VIS"), (-120.00, "BOOKING.COM HOTEL VIS")]
    ):
        out.append(_txn(trip + timedelta(days=i), amount, name))
    return out


def transactions(today: date) -> list[dict]:
    out = []
    for back in range(5, -1, -1):
        for d in _days_so_far(_month_start(today, back), today):
            out.extend(_ordinary_day(d))
    return out + _special_cases(today)


def tables(today: date) -> dict[str, list[dict]]:
    """Rows per dev table, "dataset.table" -> rows; every other raw/core/recaps table stays empty."""
    now = datetime.now(UTC)
    pulls = [now - timedelta(days=d, hours=h) for d, h in ((6, 0), (3, 0), (1, 0), (0, 5))]
    balances = [
        {
            "account_uid": ACCOUNT_UID,
            "as_of": t.isoformat(),
            "payload": {
                "balance_type": "XPCD",
                "balance_amount": {"amount": f"{amount:.2f}", "currency": "EUR"},
            },
        }
        for t, amount in zip(pulls, (8120.00, 8065.40, 8011.20, 7990.70), strict=True)
    ]
    positions = [
        {
            "instrument": {
                "ticker": "VWRPl_EQ",
                "name": "Vanguard FTSE All-World (Acc)",
                "currency": "GBX",
            },
            "quantity": 10.5,
            "currentPrice": 12000.0,
            "walletImpact": {
                "currency": "EUR",
                "currentValue": 1480.0,
                "totalCost": 1400.0,
                "unrealizedProfitLoss": 80.0,
            },
        }
    ]
    broker = [
        {
            "user_id": USER_ID,
            "provider": "trading212",
            "as_of": (t + timedelta(minutes=30)).isoformat(),
            "currency": "EUR",
            "total_value": value,
            "cash": 0.0,
            "invested_value": value,
            "unrealized_pl": value - 1400.0,
            "positions_count": 1,
            "payload": {
                "summary": {
                    "investments": {
                        "totalCost": 1400.0,
                        "currentValue": value,
                        "unrealizedProfitLoss": value - 1400.0,
                        "realizedProfitLoss": 12.0,
                    }
                },
                "positions": positions,
            },
        }
        for t, value in zip(pulls, (1440.0, 1455.0, 1470.0, 1480.0), strict=True)
    ]
    first = _month_start(today, 5) + timedelta(days=4)
    events = [
        {
            "user_id": USER_ID,
            "provider": "trading212",
            "kind": "order",
            "event_id": f"dev-order-{i}",
            "occurred_at": datetime.combine(
                first + timedelta(days=30 * i), datetime.min.time(), UTC
            ).isoformat(),
            "ticker": "VWRPl_EQ",
            "instrument_name": "Vanguard FTSE All-World (Acc)",
            "quantity": qty,
            "price": None,
            "price_currency": "GBX",
            "amount": amount,
            "currency": "EUR",
            "status": "FILLED",
            "ingested_at": now.isoformat(),
            "payload": {"fixture": True},
        }
        for i, (qty, amount) in enumerate([(5.0, -600.0), (6.0, -800.0), (-0.5, 70.0)])
    ]
    last_month = _month_start(today, 1)
    recap = "\n\n".join(
        f"## {h}\n\n{body}"
        for h, body in (
            ("Ukratko", "Potrošio si 1.050 €, 60 € manje nego mjesec prije."),
            ("Što se pomaknulo", "- Dostava: 43 €, isto kao inače."),
            ("Ponavljajući troškovi", "- Spotify 6,99 €, Anthropic 21,60 €."),
            ("Anomalije", "Ništa neobično."),
            (
                "3 konkretne akcije",
                "1. Razvrstaj Obrt Zvonko.\n2. Provjeri Glovo.\n3. Postavi cilj.",
            ),
        )
    )
    cards = [
        {"key": k, "title": t, "figure": f, "rows": [], "text": f"{t}: kratka rečenica o godini."}
        for k, t, f in (
            ("ukratko", f"{today.year}. ukratko", "6.300 € potrošeno"),
            ("stednja", "Ostalo ti je", "4.200 €"),
            ("mjeseci", "Najskuplji mjesec", "lipanj, 9.900 €"),
            ("kategorije", "Gdje je otišlo", "Ostalo"),
            ("trgovci", "Trgovci", "Lidl"),
            ("promjene", "Što se promijenilo", ""),
            ("navike", "Navike", "97 plaćanja"),
            ("stanje", "Na računima", "7.991 €"),
            ("zakljucak", "Za kraj", ""),
        )
    ]
    return {
        "recaps.monthly": [
            {
                "user_id": USER_ID,
                "month": last_month.isoformat(),
                "markdown": recap,
                "aggregates_json": {},
                "model": "fixture",
                "prompt_version": "fixture",
                "created_at": now.isoformat(),
            }
        ],
        "recaps.weekly_verdict": [
            {
                "user_id": USER_ID,
                "week_start": last_week(today).isoformat(),
                "verdict": "chill",
                "sentence": "Potrošio si 212 €, 96 € manje nego u uobičajenom tjednu.",
                "facts_json": {
                    "week_start": last_week(today).isoformat(),
                    "week_end": (last_week(today) + timedelta(days=6)).isoformat(),
                    "spend": 212,
                    "baseline": 308,
                    "delta": -96,
                    "verdict": "chill",
                },
                "model": "fixture",
                "prompt_version": "fixture",
                "created_at": now.isoformat(),
            }
        ],
        "recaps.yearly": [
            {
                "user_id": USER_ID,
                "year": today.year,
                "cards_json": cards,
                "facts_json": {},
                "model": "fixture",
                "prompt_version": "fixture",
                "created_at": now.isoformat(),
            }
        ],
        # the model was not sure about the unknown trade: a suggestion, the row stays uncategorised
        "core.merchants": [
            {
                "merchant_key": "OBRT ZVONKO VL. Z. HORVAT",
                "display_name": "Obrt Zvonko",
                "category_id": "shopping",
                "source": "llm",
                "confidence": 0.4,
                "classified_at": now.isoformat(),
                "model": "fixture",
                "prompt_version": "fixture",
            }
        ],
        "raw.eb_transactions": transactions(today),
        "raw.eb_balances": balances,
        "raw.broker_positions": broker,
        "raw.broker_events": events,
        "core.users": [{"user_id": USER_ID, "created_at": now.isoformat()}],
        "core.accounts": [
            {
                "user_id": USER_ID,
                "account_id": ACCOUNT_ID,
                "bank_id": "PBZ",
                "provider": "enable_banking",
                "provider_account_uid": ACCOUNT_UID,
                "holder_name": "BDD KORISNIK",
                "iban_masked": "0001",
                "currency": "EUR",
                "product": "Tekući račun",
                "consent_valid_until": (now + timedelta(days=150)).isoformat(),
                "consent_status": "active",
                "last_synced_at": pulls[-1].isoformat(),
                "last_sync_error_at": None,
                "last_sync_error_reason": None,
                "nickname": None,
                "hidden": False,
                "updated_at": now.isoformat(),
            }
        ],
        "core.broker_connections": [
            {
                "user_id": USER_ID,
                "provider": "trading212",
                "secret_name": "t212-dev-none",
                "connected_at": pulls[0].isoformat(),
            }
        ],
    }

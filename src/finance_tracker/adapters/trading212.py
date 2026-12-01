"""Trading 212 public API (BACKLOG investments 1). Verified against docs.trading212.com on
2026-09-22: base https://live.trading212.com (demo.trading212.com for the practice account),
`GET /api/v0/equity/account/summary` (cash, investments, totalValue; 1 req / 5 s),
`GET /api/v0/equity/positions` (1 req / 1 s) and the history pages
`GET /api/v0/equity/history/orders` and `/history/dividends` (6 req / 1 m each, cursor paging
through `nextPagePath`). The key is generated in the phone app; newer keys
are a key/secret pair sent as HTTP Basic, older ones a plain `Authorization: <key>` header, so
both are supported. Read-only endpoints only: this app never places an order.

A broker is a balance feed, not a transaction feed (SPEC D2 is about bank transactions): every
run stores one snapshot in raw.broker_positions and appends what is new in raw.broker_events
(filled orders, paid dividends). The app reads the latest snapshot and the recent events.
"""

from __future__ import annotations

import base64
import logging
from datetime import UTC, datetime
from typing import Any

import httpx

log = logging.getLogger("trading212")

LIVE_BASE = "https://live.trading212.com"
DEMO_BASE = "https://demo.trading212.com"
TIMEOUT = 30.0
HISTORY_PAGE = 50
MAX_HISTORY_PAGES = 20


class Trading212Client:
    def __init__(
        self,
        api_key: str,
        api_secret: str | None = None,
        base_url: str = LIVE_BASE,
        client: httpx.Client | None = None,
    ):
        if not api_key:
            raise ValueError("Trading 212 API key is required")
        self._base = base_url.rstrip("/")
        self._auth = (
            "Basic " + base64.b64encode(f"{api_key}:{api_secret}".encode()).decode()
            if api_secret
            else api_key
        )
        self._client = client or httpx.Client(timeout=TIMEOUT)

    def _get(self, path: str) -> Any:
        response = self._client.get(f"{self._base}{path}", headers={"Authorization": self._auth})
        response.raise_for_status()
        return response.json()

    def summary(self) -> dict:
        """Cash, invested value and total value of the account, in the account's currency."""
        return self._get("/api/v0/equity/account/summary")

    def positions(self) -> list[dict]:
        return self._get("/api/v0/equity/positions")

    def history_page(self, kind: str, limit: int = HISTORY_PAGE, path: str | None = None) -> dict:
        """One page of `orders` or `dividends`; `path` follows a previous `nextPagePath`."""
        return self._get(path or f"/api/v0/equity/history/{kind}?limit={limit}")


def _number(v) -> float | None:
    return None if v is None else float(v)


def _first(*values) -> float | None:
    """The first value the broker actually sent; 0 is a value, missing is not."""
    for v in values:
        if v is not None:
            return float(v)
    return None


def _event_row(user_id: str, kind: str, item: dict, now: datetime) -> dict | None:
    """One history item as a raw.broker_events row. Every order is kept, filled or not: raw is
    what the broker said, and the app decides what to show."""
    if kind == "dividends":
        instrument = item.get("instrument") or {}
        return {
            "user_id": user_id,
            "provider": "trading212",
            "kind": "dividend",
            "event_id": str(item.get("reference") or ""),
            "occurred_at": item.get("paidOn"),
            "ticker": item.get("ticker"),
            "instrument_name": instrument.get("name"),
            "quantity": _number(item.get("quantity")),
            "price": _number(item.get("grossAmountPerShare")),
            "price_currency": item.get("tickerCurrency"),
            "amount": _number(item.get("amount")),
            "currency": item.get("currency") or item.get("tickerCurrency"),
            "status": "PAID",
            "ingested_at": now.isoformat(),
            "payload": item,
        }
    order = item.get("order") or {}
    fill = item.get("fill") or {}
    instrument = order.get("instrument") or {}
    wallet = fill.get("walletImpact") or {}
    return {
        "user_id": user_id,
        "provider": "trading212",
        "kind": "order",
        "event_id": str(order.get("id") or fill.get("id") or ""),
        "occurred_at": fill.get("filledAt") or order.get("createdAt"),
        "ticker": order.get("ticker") or instrument.get("ticker"),
        "instrument_name": instrument.get("name"),
        # an order placed by value ("buy for 1000 EUR") has no filledQuantity, only the fill has
        "quantity": _first(order.get("filledQuantity"), fill.get("quantity")),
        # the fill price is in the instrument's currency, the money moved is in the wallet's
        "price": _number(fill.get("price")),
        "price_currency": instrument.get("currency"),
        "amount": _wallet_amount(order, wallet),
        "currency": wallet.get("currency") or order.get("currency"),
        "status": order.get("status"),
        "ingested_at": now.isoformat(),
        "payload": item,
    }


def _wallet_amount(order: dict, wallet: dict) -> float | None:
    """What the order did to the wallet: a sale pays in, a purchase pays out. The live API sends
    `walletImpact.netValue` unsigned and never `filledValue`, so the side carries the sign."""
    net = _number(wallet.get("netValue"))
    if net is None:
        net = _number(order.get("filledValue"))
    if net is None:
        return None
    return abs(net) if (order.get("side") or "").upper() == "SELL" else -abs(net)


def history(
    client: Trading212Client,
    user_id: str,
    known_ids: set[str],
    now: datetime | None = None,
    max_pages: int = MAX_HISTORY_PAGES,
) -> list[dict]:
    """Every filled order and paid dividend the store does not have yet. Paging stops at the
    first page that adds nothing new, so a daily run costs two calls and a backfill a few more."""
    now = now or datetime.now(UTC)
    rows: list[dict] = []
    for kind in ("orders", "dividends"):
        path: str | None = None
        for _ in range(max_pages):
            page = client.history_page(kind, path=path)
            items = page.get("items") or []
            fresh = [
                row
                for row in (_event_row(user_id, kind, item, now) for item in items)
                if row and row["event_id"] and row["event_id"] not in known_ids
            ]
            rows.extend(fresh)
            path = page.get("nextPagePath")
            if not path or not fresh:
                break
    log.info("broker history: %d new event(s)", len(rows))
    return rows


def snapshot(client: Trading212Client, user_id: str, now: datetime | None = None) -> dict:
    """One raw.broker_positions row: what the broker is worth right now, positions included."""
    now = now or datetime.now(UTC)
    summary = client.summary()
    positions = client.positions()
    return {
        "user_id": user_id,
        "provider": "trading212",
        "as_of": now.isoformat(),
        "currency": summary.get("currency") or "EUR",
        "total_value": float(summary.get("totalValue") or 0),
        "cash": float((summary.get("cash") or {}).get("availableToTrade") or 0),
        "invested_value": float((summary.get("investments") or {}).get("currentValue") or 0),
        "unrealized_pl": float((summary.get("investments") or {}).get("unrealizedProfitLoss") or 0),
        "positions_count": len(positions),
        "payload": {"summary": summary, "positions": positions},
    }

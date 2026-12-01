"""Filled orders and paid dividends as raw.broker_events rows.

The payloads are the ones the live API returned on 2026-09-22 (the first run against the owner's
account): a history order is {order, fill} with the money in `fill.walletImpact.netValue` and no
`filledValue` at all, and the fill price is in the instrument's currency, not the wallet's.
"""

from finance_tracker.adapters.trading212 import Trading212Client, history

ORDER = {
    "order": {
        "id": 111,
        "ticker": "BRK_B_US_EQ",
        "side": "BUY",
        "status": "FILLED",
        "filledQuantity": 2.6,
        "currency": "EUR",
        "createdAt": "2025-10-21T16:34:06.000+03:00",
        "instrument": {
            "name": "Berkshire Hathaway (Class B)",
            "ticker": "BRK_B_US_EQ",
            "currency": "USD",
        },
    },
    "fill": {
        "id": 222,
        "price": 422.44,
        "quantity": 2.6,
        "filledAt": "2025-10-21T16:35:00.000+03:00",
        "walletImpact": {"currency": "EUR", "netValue": 1098.35, "fxRate": 1.16},
    },
}
# bought for a round sum: the order carries no quantity at all, only the fill does
BY_VALUE = {
    "order": {
        **{k: v for k, v in ORDER["order"].items() if k != "filledQuantity"},
        "id": 777,
        "strategy": "VALUE",
        "value": 1000.0,
    },
    "fill": {
        "id": 888,
        "price": 4671.0,
        "quantity": 19.45,
        "filledAt": "2026-06-19T13:51:23.000Z",
        "walletImpact": {"currency": "EUR", "netValue": 1049.48},
    },
}
SALE = {
    "order": {**ORDER["order"], "id": 333, "side": "SELL", "filledQuantity": -2.6},
    "fill": {
        "id": 444,
        "price": 430.0,
        "filledAt": "2026-01-05T10:00:00.000+02:00",
        "walletImpact": {"currency": "EUR", "netValue": 500.0},
    },
}
UNFILLED = {"order": {**ORDER["order"], "id": 555, "filledQuantity": 0, "status": "CANCELLED"}}
DIVIDEND = {
    "reference": "div-1",
    "ticker": "VWCE",
    "paidOn": "2026-03-14T00:00:00.000Z",
    "amount": 12.34,
    "grossAmountPerShare": 0.41,
    "quantity": 30,
    "currency": "EUR",
    "instrument": {"name": "Vanguard FTSE All-World"},
}


class _Response:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _Http:
    """Two pages of orders, one of dividends, so paging and its stop are both exercised."""

    def __init__(self):
        self.urls: list[str] = []

    def get(self, url, headers=None):
        self.urls.append(url)
        if "history/orders" in url and "cursor" not in url:
            return _Response(
                {
                    "items": [ORDER, UNFILLED, BY_VALUE],
                    "nextPagePath": "/api/v0/equity/history/orders?cursor=1",
                }
            )
        if "history/orders" in url:
            return _Response({"items": [SALE], "nextPagePath": None})
        return _Response({"items": [DIVIDEND], "nextPagePath": None})


def _rows(known=frozenset()):
    http = _Http()
    return http, history(Trading212Client("k", "s", client=http), "u1", set(known))


def test_a_purchase_is_negative_and_a_sale_positive():
    """The live API sends netValue unsigned, so the side is what says which way the money went."""
    _, rows = _rows()
    by_id = {r["event_id"]: r for r in rows}
    assert by_id["111"]["amount"] == -1098.35
    assert by_id["333"]["amount"] == 500.0
    assert by_id["111"]["quantity"] == 2.6 and by_id["111"]["price"] == 422.44
    assert by_id["111"]["instrument_name"] == "Berkshire Hathaway (Class B)"


def test_the_money_is_in_the_wallet_currency_and_the_price_in_the_instruments():
    _, rows = _rows()
    order = next(r for r in rows if r["event_id"] == "111")
    assert order["currency"] == "EUR" and order["price_currency"] == "USD"


def test_an_order_placed_by_value_takes_its_quantity_from_the_fill():
    _, rows = _rows()
    bought = next(r for r in rows if r["event_id"] == "777")
    assert bought["quantity"] == 19.45 and bought["amount"] == -1049.48


def test_an_order_that_never_filled_is_still_stored_without_money():
    """raw keeps what the broker said; the screen decides what is worth showing."""
    _, rows = _rows()
    cancelled = next(r for r in rows if r["event_id"] == "555")
    assert cancelled["status"] == "CANCELLED"
    assert cancelled["amount"] is None and not cancelled["quantity"]


def test_a_dividend_keeps_its_reference_and_the_day_it_was_paid():
    _, rows = _rows()
    dividend = next(r for r in rows if r["kind"] == "dividend")
    assert dividend["event_id"] == "div-1" and dividend["amount"] == 12.34
    assert dividend["occurred_at"] == "2026-03-14T00:00:00.000Z"
    assert dividend["ticker"] == "VWCE" and dividend["price"] == 0.41


def test_known_events_are_not_fetched_twice_and_paging_stops():
    """A daily run sees only known orders on the first page, so it must not walk the history."""
    http, rows = _rows(known={"111", "555", "777", "div-1"})
    assert rows == []
    order_pages = [u for u in http.urls if "history/orders" in u]
    assert len(order_pages) == 1, order_pages

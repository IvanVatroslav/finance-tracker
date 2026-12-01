"""Prinos ulaganja: built from the broker's summary as it arrives from Trading 212 (the shape the
live API returned on 2026-09-23), so "Uloženo" is the cost, never the current value."""

from finance_tracker.app.store.investments import _position, investment_return

SUMMARY = {
    "currency": "EUR",
    "totalValue": 5937.78,
    "investments": {
        "currentValue": 5937.78,
        "realizedProfitLoss": 349.82,
        "totalCost": 6342.59,
        "unrealizedProfitLoss": -404.81,
    },
}


def test_return_adds_open_loss_sales_and_dividends():
    got = investment_return(SUMMARY, 4.64)
    assert got["cost"] == 6342.59 and got["value"] == 5937.78
    assert got["total_pl"] == -50.35  # -404.81 + 349.82 + 4.64
    assert round(got["unrealized_pct"], 4) == -0.0638


def test_no_cost_means_no_percentage():
    got = investment_return({}, 0.0)
    assert got["cost"] == 0 and got["unrealized_pct"] is None and got["total_pl"] == 0


def test_a_position_carries_its_cost():
    p = _position(
        {
            "instrument": {"ticker": "X", "name": "X", "currency": "GBX"},
            "quantity": 2,
            "currentPrice": 4675,
            "walletImpact": {
                "currency": "EUR",
                "currentValue": 1148.58,
                "totalCost": 1098.35,
                "unrealizedProfitLoss": 50.23,
            },
        }
    )
    assert p["cost"] == 1098.35 and p["value"] == 1148.58

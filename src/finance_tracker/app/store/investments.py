"""Trading 212: the latest snapshot, its return, dividends and orders."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from finance_tracker import snapshots as snapshot_math
from finance_tracker.amounts import to_float
from finance_tracker.app.store.core import Store, param
from finance_tracker.app.store.snapshot import SnapshotCache


def _month_ago(iso: str) -> str:
    return (datetime.fromisoformat(iso) - timedelta(days=30)).isoformat()


def _position(raw: dict) -> dict:
    """One Trading 212 position, with the money already in the wallet's currency: the broker's
    `walletImpact` carries it, while `currentPrice` is in the instrument's own (a GBX price
    printed as euros was off by a factor of a hundred)."""
    instrument = raw.get("instrument") or {}
    wallet = raw.get("walletImpact") or {}
    return {
        "ticker": instrument.get("ticker") or raw.get("ticker"),
        "name": instrument.get("name"),
        "quantity": to_float(raw.get("quantity")),
        "price": to_float(raw.get("currentPrice")),
        "price_currency": instrument.get("currency"),
        "value": to_float(wallet.get("currentValue")),
        "unrealized_pl": to_float(wallet.get("unrealizedProfitLoss")),
        "cost": to_float(wallet.get("totalCost")),
        "currency": wallet.get("currency"),
    }


def investment_return(summary: dict, dividends: float) -> dict:
    """Prinos ulaganja, from the broker's own summary (BACKLOG ideas 4): what the open positions
    cost and are worth, what sales already realised, and the dividends paid. `invested_value` in
    raw.broker_positions is the current value of the positions, not what went in; `totalCost` is."""
    inv = summary.get("investments") or {}
    cost, value = to_float(inv.get("totalCost")), to_float(inv.get("currentValue"))
    unrealized, realized = (
        to_float(inv.get("unrealizedProfitLoss")),
        to_float(inv.get("realizedProfitLoss")),
    )
    total = unrealized + realized + dividends
    return {
        "cost": round(cost, 2),
        "value": round(value, 2),
        "unrealized_pl": round(unrealized, 2),
        "unrealized_pct": unrealized / cost if cost else None,
        "realized_pl": round(realized, 2),
        "dividends": round(dividends, 2),
        "total_pl": round(total, 2),
    }


class Investments:
    def __init__(self, store: Store, snapshots: SnapshotCache):
        self._store = store
        self._snapshots = snapshots

    def investments(self, user_id: str) -> dict | None:
        """The latest broker snapshot and the one closest to 30 days before it (BACKLOG
        investments 1). None when no broker is connected."""
        rows = self._store.cached(
            "investments",
            f"""
            select as_of, currency, total_value, cash, invested_value, unrealized_pl,
                   positions_count, payload
            from `{self._store.project}.raw.broker_positions`
            where user_id = @user_id
            order by as_of desc limit 60
            """,
            [param("user_id", "STRING", user_id)],
        )
        if not rows:
            return None
        latest = rows[0]
        older = [row for row in rows[1:] if row["as_of"] <= _month_ago(latest["as_of"])]
        payload = latest["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        return {
            **{k: v for k, v in latest.items() if k != "payload"},
            "previous_total_value": older[0]["total_value"] if older else None,
            # one point per snapshot, oldest first, for the 30-day line
            "series": [
                {"as_of": str(row["as_of"]), "total_value": to_float(row["total_value"])}
                for row in reversed(rows)
                if row["total_value"] is not None
            ],
            "events": self.broker_events(user_id),
            "return": investment_return(payload.get("summary") or {}, self.dividends(user_id)),
            "positions": sorted(
                (_position(position) for position in payload.get("positions") or []),
                key=lambda position: -(position["value"] or 0),
            )[:25],
        }

    def dividends(self, user_id: str) -> float:
        """Every dividend the broker has paid, in the wallet's currency."""
        rows = self._store.cached(
            "dividends",
            f"""select coalesce(sum(amount), 0) as total from `{self._store.project}.raw.broker_events`
                where user_id = @user_id and kind = 'dividend' and amount is not null""",
            [param("user_id", "STRING", user_id)],
        )
        return to_float(rows[0]["total"]) if rows else 0.0

    def snapshots(self, user_id: str) -> list[dict]:
        """Analiza > Stanje: every bank pull with the broker value nearest to it, oldest first."""
        user_params = [param("user_id", "STRING", user_id)]
        balances = self._store.cached(
            "snapshot_balances",
            f"""
            select timestamp_trunc(b.as_of, minute) as taken_at, a.account_id,
                   any_value(cast(json_value(b.payload, '$.balance_amount.amount') as float64)) as amount
            from `{self._store.project}.raw.eb_balances` b
            join `{self._store.project}.core.accounts` a on a.provider_account_uid = b.account_uid
            where a.user_id = @user_id and not coalesce(a.hidden, false)
            group by 1, 2""",
            user_params,
        )
        broker = self._store.cached(
            "snapshot_broker",
            f"""select as_of, total_value from `{self._store.project}.raw.broker_positions`
                where user_id = @user_id and coalesce(currency, 'EUR') = 'EUR'""",
            user_params,
        )
        return snapshot_math.build(balances, broker)

    def snapshot_diff(self, user_id: str, first: str, second: str) -> dict | None:
        """What happened between two snapshots; None when either is not the caller's."""
        by_time = {snapshot["taken_at"]: snapshot for snapshot in self.snapshots(user_id)}
        if first not in by_time or second not in by_time:
            return None
        return snapshot_math.diff(
            by_time[first], by_time[second], self._snapshots.snapshot(user_id).txns
        )

    def broker_events(self, user_id: str, limit: int = 30) -> list[dict]:
        """Filled orders and paid dividends, newest first. An order that never filled moved no
        money, so it is stored but not shown."""
        return self._store.cached(
            "broker_events",
            f"""
            select kind, occurred_at, ticker, instrument_name, quantity, price, price_currency,
                   amount, currency, status
            from `{self._store.project}.raw.broker_events`
            where user_id = @user_id and amount is not null
            order by occurred_at desc limit @limit
            """,
            [param("user_id", "STRING", user_id), param("limit", "INT64", limit)],
        )

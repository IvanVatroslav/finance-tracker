"""Numbers as they come out of BigQuery rows and JSON."""

from __future__ import annotations

from typing import Any


def to_float(v: Any) -> float:
    """A nullable NUMERIC/FLOAT64 (Decimal, float, int or None) as a float; None counts as 0."""
    return float(v or 0)

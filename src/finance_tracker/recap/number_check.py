"""A model sentence with a number that is not in the facts is refused (the model must not invent
a figure): the Godišnji pregled and the weekly verdict both check their sentences here."""

from __future__ import annotations

import re
from datetime import date

NUMBER = re.compile(r"\d[\d.]*\d|\d")


def _numbers(facts) -> set[str]:
    """Every number the facts hold, written the ways a sentence may write it."""
    out: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, int | float) and not isinstance(node, bool):
            whole = abs(round(node))
            out.update({str(whole), f"{whole:,}".replace(",", ".")})

    walk(facts)
    return out


def foreign_numbers(text: str, facts, allowed: set[str] = frozenset()) -> list[str]:
    """Numbers in a sentence that neither the facts nor `allowed` hold."""
    known = _numbers(facts) | set(allowed)
    return [found.rstrip(".") for found in NUMBER.findall(text) if found.rstrip(".") not in known]


def day_and_month(day: date) -> set[str]:
    """How a sentence writes a date: "18. 10." is two numbers."""
    return {str(day.day), str(day.month)}


def unknown_numbers(text: str, facts: dict) -> list[str]:
    """Godišnji pregled: years and the dates of the running year count as known."""
    through = date.fromisoformat(facts["through"])
    return foreign_numbers(
        text, facts, {str(facts["year"]), str(facts["year"] - 1)} | day_and_month(through)
    )

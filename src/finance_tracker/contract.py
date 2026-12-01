"""Normalized transaction contract shared by every provider adapter (SPEC D2, section 5).

An adapter's only job is to produce Transaction rows. Everything provider specific
(pagination, auth, CSV quirks) stays in the adapter. Counterparty normalization lives in
dbt staging, but normalize_counterparty is kept here too so the CSV adapter, tests and
the categorize job agree on one definition.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class Provider(StrEnum):
    ENABLE_BANKING = "enable_banking"
    CSV = "csv"


class Direction(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class Status(StrEnum):
    BOOKED = "booked"
    PENDING = "pending"
    # a pending row the bank stopped reporting: booked under another reference, or dropped
    SUPERSEDED = "superseded"


class Transaction(BaseModel):
    """One row of staging.transactions, as produced by an adapter before dbt touches it."""

    user_id: str
    account_id: str
    bank_id: str = Field(description="Bank code, e.g. PBZ, ZABA")
    provider: Provider
    entry_reference: str | None = Field(
        default=None, description="Provider dedup key; None for CSV rows without one"
    )
    row_number: int | None = Field(default=None, description="CSV only: 1-based row in source file")
    booking_date: date
    value_date: date | None = None
    amount: Decimal = Field(description="Signed; negative = outflow")
    currency: str = Field(min_length=3, max_length=3)
    status: Status = Status.BOOKED
    counterparty_name: str | None = None
    counterparty_iban: str | None = None
    remittance_info: str | None = None
    bank_transaction_code: str | None = None
    raw_ref: str | None = Field(
        default=None,
        description="Pointer to the raw row: file path + row, or account_uid + entry_reference",
    )
    ingested_at: datetime | None = None

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, v: str) -> str:
        return v.upper()

    @property
    def direction(self) -> Direction:
        return Direction.DEBIT if self.amount < 0 else Direction.CREDIT

    @property
    def counterparty_name_norm(self) -> str | None:
        return normalize_counterparty(self.counterparty_name)

    @property
    def transaction_id(self) -> str:
        """sha256 of the natural key (SPEC section 5, staging.transactions)."""
        if self.entry_reference:
            key = f"{self.provider}|{self.account_id}|{self.entry_reference}"
        else:
            if self.row_number is None:
                raise ValueError("transaction without entry_reference needs row_number")
            key = "|".join(
                [
                    self.account_id,
                    self.booking_date.isoformat(),
                    str(self.amount),
                    self.counterparty_name or "",
                    self.remittance_info or "",
                    str(self.row_number),
                ]
            )
        return hashlib.sha256(key.encode("utf-8")).hexdigest()


# Patterns stripped from counterparty names before rule matching. BACKLOG data #3 lists
# further improvements. Order matters: masks first, then prefixes, then trailing noise.
_CARD_MASK = re.compile(r"\b\d{4,6}\*+\d{2,4}\b|\*{3,}\d{2,4}\b")
# A card refund descriptor ("POVRAT TRANS. 009ODOBRENJE-AMAZON...") must normalize to the same
# merchant as the purchase so it inherits its category and nets against it.
_PREFIX = re.compile(
    r"^(POVRAT (TRANS\.|POS) ?\d*ODOBRENJE-\s*|(REZERVACIJA POS PLA[ĆC]ANJE|PBZ POS|POS|ATM|KARTICA|CARD)\s+)",
    re.IGNORECASE,
)
_TERMINAL_ID = re.compile(r"\b[A-Z]{0,3}\d{5,}\b")
# foreign-currency card rows end with the original amount and ISO numeric code: "39,92 (840)"
_FOREIGN_AMOUNT = re.compile(r"\s+\d+(?:[.,]\d{2})?\s*\(\d{3}\)\s*$")
# PBZ card terminals: "PBZ POS PBZ9KAUFLAND ZAGREB" carries the bank prefix PBZ + one char
# (6..9 or T) glued to the merchant name. Stripped only when letters follow, so a real
# counterparty called "PBZ" or "PBZ CARD" is untouched. No lookahead: BigQuery is RE2.
_TERMINAL_PREFIX = re.compile(r"^PBZ[0-9T]([A-Z]{3,})")
# store numbers: a short code token ("P-19", "PJ28", "OJ65", "MP02", "PO31") or up to four digits
# glued to a word of four letters or more ("LIDLLHR0196", "DECENTIA18"); "A1", "DMK056" and
# "GYMS4YOU" stay as they are (BACKLOG data 3, owner: ids yes, casing no)
_STORE_TOKEN = re.compile(r"\b(?:P|PJ|OJ|MP|PO|F)-?\d{1,4}\b")
_GLUED_STORE_ID = re.compile(r"\b([A-Z]{4,})\d{1,4}\b")
_MULTISPACE = re.compile(r"\s+")


def normalize_counterparty(name: str | None) -> str | None:
    """Upper-case, strip card masks, POS/ATM prefixes, terminal IDs, collapse spaces.

    Intentionally conservative: it must never merge two different merchants. City suffixes
    stay for v1 because rules match on the merchant prefix anyway and stripping cities
    without a list is error prone.
    """
    if name is None:
        return None
    normalized = name.strip().upper()
    normalized = _CARD_MASK.sub(" ", normalized)
    normalized = _PREFIX.sub("", normalized)
    normalized = _TERMINAL_PREFIX.sub(r"\1", normalized)
    normalized = _FOREIGN_AMOUNT.sub("", normalized)
    normalized = _TERMINAL_ID.sub(" ", normalized)
    normalized = _STORE_TOKEN.sub(" ", normalized)
    normalized = _GLUED_STORE_ID.sub(r"\1", normalized)
    normalized = _MULTISPACE.sub(" ", normalized).strip(" -,.")
    return normalized or None

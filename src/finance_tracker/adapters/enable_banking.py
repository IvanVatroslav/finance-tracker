"""Enable Banking adapter (SPEC section 4). Adapter #1.

Endpoints and fields verified against the live API on 2026-09-20 with the PBZ account
(SPEC section 12). Auth: JWT signed RS256 with the application private key, kid = application
id, short expiry, sent as Bearer. Private key and application id come from Secret Manager.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum

import httpx
import jwt

from finance_tracker.contract import Provider, Status, Transaction

log = logging.getLogger("enable_banking")

API_BASE = "https://api.enablebanking.com"
JWT_TTL_SECONDS = 300
# TransactionsFetchStrategy in the API reference: Enable Banking finds the longest period the
# bank still gives instead of failing on a date_from the bank refuses. May cost extra bank calls.
STRATEGY_LONGEST = "longest"
# The FAQ's advice for ASPSP_ERROR starts with "after 1 minute"; later tries are the next day's run.
RETRY_DELAY_SECONDS = 60

_STATUS = {"BOOK": Status.BOOKED, "PDNG": Status.PENDING}
# Remittance lines that are payment references, not merchant text:
# "HR0541572-3215407015-1804", "HR99", "HR00 123-456".
_REFERENCE_LINE = re.compile(r"^HR\d{2}[\d\s-]*$")


class BankErrorReason(StrEnum):
    """Why a call to Enable Banking failed, in terms of what a human does about it."""

    CONSENT = "consent"
    BANK_UNAVAILABLE = "bank_unavailable"
    RATE_LIMITED = "rate_limited"
    INVALID_REQUEST = "invalid_request"
    APP_ACCESS = "app_access"
    UNEXPECTED = "unexpected"


# ErrorResponse.error codes from https://enablebanking.com/docs/api/reference/ (ErrorCode,
# read 2026-09-28) whose meaning the HTTP status alone does not carry. Every other code falls
# back to the status (_reason_for). The FAQ (https://enablebanking.com/docs/faq/) says
# EXPIRED_SESSION also comes before valid_until when the bank drops the consent early.
_CODE_REASONS = {
    "EXPIRED_SESSION": BankErrorReason.CONSENT,
    "REVOKED_SESSION": BankErrorReason.CONSENT,
    "CLOSED_SESSION": BankErrorReason.CONSENT,
    "SESSION_DOES_NOT_EXIST": BankErrorReason.CONSENT,
    "WRONG_SESSION_STATUS": BankErrorReason.CONSENT,
    "ASPSP_PSU_ACTION_REQUIRED": BankErrorReason.CONSENT,
    "ASPSP_ACCOUNT_NOT_ACCESSIBLE": BankErrorReason.CONSENT,
    "ACCOUNT_DOES_NOT_EXIST": BankErrorReason.CONSENT,
    "ASPSP_ERROR": BankErrorReason.BANK_UNAVAILABLE,
    "ASPSP_TIMEOUT": BankErrorReason.BANK_UNAVAILABLE,
    "ASPSP_RATE_LIMIT_EXCEEDED": BankErrorReason.RATE_LIMITED,
    "ACCESS_DENIED": BankErrorReason.APP_ACCESS,
    "AUTHORIZATION_NOT_PROVIDED": BankErrorReason.APP_ACCESS,
    "UNAUTHORIZED_ACCESS": BankErrorReason.APP_ACCESS,
    "UNAUTHORIZED_IP": BankErrorReason.APP_ACCESS,
    "NO_ACCOUNTS_ADDED": BankErrorReason.APP_ACCESS,
}

# One line for the human reading the job log or the alert.
BANK_ERROR_HINTS = {
    BankErrorReason.CONSENT: "the bank consent expired, was revoked or needs the user's action: "
    "renew it in the app (Postavke > bank > Obnovi suglasnost) or run the consent flow by hand "
    "and scripts/register_session.py (SPEC section 4)",
    BankErrorReason.BANK_UNAVAILABLE: "the bank or Enable Banking failed or timed out; "
    "usually temporary, the next daily run catches up from the last booked day",
    BankErrorReason.RATE_LIMITED: "the bank's limit on unattended fetches (PSD2: about 4 a day) "
    "is used up; Enable Banking advises waiting 6 hours, the next daily run will do",
    BankErrorReason.INVALID_REQUEST: "Enable Banking rejected the request itself; read the "
    "message, the code or the API changed",
    BankErrorReason.APP_ACCESS: "Enable Banking rejected the application: check its key and "
    "status in the Enable Banking Control Panel",
    BankErrorReason.UNEXPECTED: "not a documented bank error; read the traceback",
}


class BankError(Exception):
    """A failed Enable Banking call, classified. provider_code is ErrorResponse.error."""

    def __init__(
        self,
        *,
        reason: BankErrorReason,
        status: int | None,
        provider_code: str | None,
        message: str,
        operation: str,
    ):
        self.reason = reason
        self.status = status
        self.provider_code = provider_code
        self.message = message
        self.operation = operation
        super().__init__(
            f"{operation} failed: {reason} (status {status}, code {provider_code}): {message}"
        )

    @property
    def hint(self) -> str:
        return BANK_ERROR_HINTS[self.reason]


@dataclass(frozen=True)
class Bank:
    """A bank the app can connect. bank_id is ours (core.accounts.bank_id); aspsp_name and
    country are Enable Banking's, spelled as GET /aspsps lists them (the logo URL is case
    sensitive too)."""

    bank_id: str
    aspsp_name: str
    country: str

    @property
    def aspsp(self) -> dict[str, str]:
        return {"name": self.aspsp_name, "country": self.country}


# Both listed by GET /aspsps?country=HR as personal, REDIRECT, maximum_consent_validity 180 days
# (PBZ verified 2026-09-20, Revolut 2026-10-01).
BANKS = {
    bank.bank_id: bank for bank in (Bank("PBZ", "PBZ", "HR"), Bank("REVOLUT", "Revolut", "HR"))
}


def bank_for_aspsp(aspsp: dict) -> Bank:
    """The registered bank behind the aspsp {name, country} of a POST /sessions response."""
    for bank in BANKS.values():
        if (bank.aspsp_name, bank.country) == (aspsp.get("name"), aspsp.get("country")):
            return bank
    raise ValueError(
        f"no bank registered for ASPSP {aspsp.get('name')!r} in {aspsp.get('country')!r}"
    )


@dataclass(frozen=True)
class SourceAccount:
    """The account a raw transaction was fetched from; holder_name marks the owner's own name."""

    user_id: str
    account_id: str
    account_uid: str
    holder_name: str | None
    bank_id: str


def make_jwt(application_id: str, private_key_pem: str) -> str:
    now = int(time.time())
    payload = {
        "iss": "enablebanking.com",
        "aud": "api.enablebanking.com",
        "iat": now,
        "exp": now + JWT_TTL_SECONDS,
    }
    return jwt.encode(payload, private_key_pem, algorithm="RS256", headers={"kid": application_id})


def _reason_for(status: int | None, provider_code: str | None) -> BankErrorReason:
    """The documented code decides; the HTTP status only when the code is missing or unknown."""
    if provider_code in _CODE_REASONS:
        return _CODE_REASONS[provider_code]
    if status is None:
        return BankErrorReason.UNEXPECTED
    if status in (401, 403):
        return BankErrorReason.APP_ACCESS
    if status == 429:
        return BankErrorReason.RATE_LIMITED
    if status == 408 or status >= 500:
        return BankErrorReason.BANK_UNAVAILABLE
    if 400 <= status < 500:
        return BankErrorReason.INVALID_REQUEST
    return BankErrorReason.UNEXPECTED


def bank_error_from(response: httpx.Response, operation: str) -> BankError:
    """A failed response as a BankError. The body is the documented ErrorResponse
    {message, code, error, detail}; a body that is not JSON keeps its first 300 characters."""
    try:
        body = response.json()
    except ValueError:  # an HTML error page from a proxy, not the API's JSON
        body = {"message": response.text[:300]}
    if not isinstance(body, dict):
        body = {"message": str(body)[:300]}
    provider_code = body.get("error") if isinstance(body.get("error"), str) else None
    message = str(body.get("message") or "")
    if body.get("detail"):
        message = f"{message} ({str(body['detail'])[:300]})"
    return BankError(
        reason=_reason_for(response.status_code, provider_code),
        status=response.status_code,
        provider_code=provider_code,
        message=message,
        operation=operation,
    )


def check_response(response: httpx.Response, operation: str) -> None:
    """Raise a BankError for a non-2xx response. The bare status alone left the 2026-09-27
    ingest failure (400 on both PBZ accounts) with no reason in the job log."""
    if response.is_success:
        return
    raise bank_error_from(response, operation)


def is_transient(error: BankError) -> bool:
    """Worth one more try a minute later: the bank or Enable Banking failed or timed out (5xx,
    408, ASPSP_ERROR, ASPSP_TIMEOUT, network) or Enable Banking's own 429. Never the bank's
    ASPSP_RATE_LIMIT_EXCEEDED (the PSD2 daily quota; the FAQ says wait 6 hours), a consent,
    request or application error."""
    if error.provider_code == "ASPSP_RATE_LIMIT_EXCEEDED":
        return False
    return error.reason in (BankErrorReason.BANK_UNAVAILABLE, BankErrorReason.RATE_LIMITED)


class EnableBankingClient:
    def __init__(
        self,
        application_id: str,
        private_key_pem: str,
        base_url: str = API_BASE,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._app_id = application_id
        self._key = private_key_pem
        self._http = httpx.Client(base_url=base_url, timeout=60, transport=transport)
        self._sleep = sleep

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_jwt(self._app_id, self._key)}"}

    def _send(self, method: str, path: str, operation: str, **kwargs) -> httpx.Response:
        """One API call; a network failure or a non-2xx answer becomes a BankError."""
        try:
            response = self._http.request(method, path, headers=self._headers(), **kwargs)
        except httpx.TransportError as exc:
            raise BankError(
                reason=BankErrorReason.BANK_UNAVAILABLE,
                status=None,
                provider_code=None,
                message=f"{type(exc).__name__}: {exc}",
                operation=operation,
            ) from exc
        check_response(response, operation)
        return response

    def _get(self, path: str, operation: str, **kwargs) -> httpx.Response:
        """An unattended read: a transient failure gets one more try after RETRY_DELAY_SECONDS.
        The consent calls (POST) are never retried, a person waits on them in the app."""
        try:
            return self._send("GET", path, operation, **kwargs)
        except BankError as exc:
            if not is_transient(exc):
                raise
            log.warning(
                "%s; retrying once in %d s",
                exc,
                RETRY_DELAY_SECONDS,
                extra={
                    "reason": exc.reason.value,
                    "status": exc.status,
                    "provider_code": exc.provider_code,
                    "operation": exc.operation,
                },
            )
        self._sleep(RETRY_DELAY_SECONDS)
        return self._send("GET", path, operation, **kwargs)

    def start_auth(
        self,
        aspsp: dict,
        redirect_url: str,
        state: str,
        valid_until: datetime,
        psu_type: str = "personal",
    ) -> str:
        """POST /auth -> URL to open in the browser (flow step 1). aspsp is Bank.aspsp.

        valid_until must be at most the ASPSP's maximum_consent_validity in the future; PBZ
        and Revolut allow 180 days exactly, so callers pass 179 days to survive clock drift.
        """
        body = {
            "access": {"valid_until": valid_until.replace(microsecond=0).isoformat()},
            "aspsp": aspsp,
            "redirect_url": redirect_url,
            "psu_type": psu_type,
            "state": state,
        }
        return self._send("POST", "/auth", "start auth", json=body).json()["url"]

    def create_session(self, code: str) -> dict:
        """POST /sessions -> {session_id, accounts[], access{valid_until,...}, aspsp, psu_type}."""
        return self._send("POST", "/sessions", "create session", json={"code": code}).json()

    def transactions(
        self, account_uid: str, date_from: date | None = None, strategy: str | None = None
    ) -> Iterator[dict]:
        """GET /accounts/{uid}/transactions with continuation_key pagination. Raw dicts.

        PBZ returned 18 months in a single page on 2026-09-20; pagination is kept for other
        banks and for the day the page limit changes. strategy is STRATEGY_LONGEST or nothing.
        """
        params: dict[str, str] = {}
        if date_from:
            params["date_from"] = date_from.isoformat()
        if strategy:
            params["strategy"] = strategy
        while True:
            page = self._get(
                f"/accounts/{account_uid}/transactions", "transactions", params=params
            ).json()
            yield from page.get("transactions", [])
            key = page.get("continuation_key")
            if not key:
                return
            params["continuation_key"] = key

    def balances(self, account_uid: str) -> list[dict]:
        return self._get(f"/accounts/{account_uid}/balances", "balances").json()["balances"]


def _party_name(party: dict | None) -> str | None:
    if not party:
        return None
    name = (party.get("name") or "").strip()
    return name if name and name != "-" else None


def _party_iban(account: dict | None) -> str | None:
    if not account:
        return None
    return account.get("iban") or None


def _bank_transaction_code(code: dict | str | None) -> str | None:
    """PBZ sends nothing; Revolut sends the reference's BankTransactionCode object
    {description, code, sub_code} (seen 2026-10-01: TOPUP and TRANSFER, no sub_code). Kept as
    "CODE", or "CODE/SUB_CODE" when the bank gives both."""
    if not code:
        return None
    if isinstance(code, str):
        return code
    parts = [code.get("code"), code.get("sub_code")]
    return "/".join(part for part in parts if part) or None


def merchant_from_remittance(lines: list[str] | None) -> str | None:
    """First remittance line that is not a payment reference.

    PBZ card payments carry the owner's own name as creditor and the terminal text in
    remittance_information, e.g. ["HR0541572-...-1804", "PBZ POS PBZTTIFONBPJARUN ZAGREB"].
    """
    for line in lines or []:
        line = (line or "").strip()
        if line and not _REFERENCE_LINE.match(line):
            return line
    return None


def map_transaction(
    raw: dict, account: SourceAccount, *, ingested_at: datetime | None = None
) -> Transaction:
    """Enable Banking transaction dict -> contract.Transaction.

    Amount sign comes from credit_debit_indicator (the API amount is always positive).
    The counterparty is the creditor for debits and the debtor for credits, unless that is
    the account holder, "-" or missing; then the merchant text from remittance is used.
    """
    is_debit = raw.get("credit_debit_indicator") == "DBIT"
    amount = Decimal(str(raw["transaction_amount"]["amount"]))
    if is_debit:
        amount = -amount
    party = raw.get("creditor") if is_debit else raw.get("debtor")
    party_account = raw.get("creditor_account") if is_debit else raw.get("debtor_account")
    name = _party_name(party)
    holder_name = account.holder_name
    if name is None or (holder_name and name.casefold() == holder_name.casefold()):
        name = merchant_from_remittance(raw.get("remittance_information"))
    lines = [line for line in (raw.get("remittance_information") or []) if line]
    booking = raw.get("booking_date") or raw.get("value_date") or raw.get("transaction_date")
    if not booking:
        raise ValueError(f"transaction {raw.get('entry_reference')} has no date")
    entry_reference = raw.get("entry_reference")
    if not entry_reference:
        raise ValueError("transaction without entry_reference")
    return Transaction(
        user_id=account.user_id,
        account_id=account.account_id,
        bank_id=account.bank_id,
        provider=Provider.ENABLE_BANKING,
        entry_reference=str(entry_reference),
        booking_date=date.fromisoformat(booking),
        value_date=date.fromisoformat(raw["value_date"]) if raw.get("value_date") else None,
        amount=amount,
        currency=raw["transaction_amount"]["currency"],
        status=_STATUS.get(raw.get("status") or "", Status.PENDING),
        counterparty_name=name,
        counterparty_iban=_party_iban(party_account),
        remittance_info=" | ".join(lines) if lines else None,
        bank_transaction_code=_bank_transaction_code(raw.get("bank_transaction_code")),
        raw_ref=f"{account.account_uid}/{entry_reference}",
        ingested_at=ingested_at or datetime.now(UTC),
    )

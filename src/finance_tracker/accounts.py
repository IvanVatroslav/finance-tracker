"""core.users / core.accounts maintenance (SPEC section 5).

register_session() turns a POST /sessions response into account rows; the consent service
calls it on callback and scripts/register_session.py calls it for a session created by hand.
Only the last 4 IBAN characters are stored (SPEC section 9).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from google.cloud import bigquery

from finance_tracker.adapters.enable_banking import bank_for_aspsp
from finance_tracker.contract import Provider

LINKED_CURRENCY = "EUR"


@dataclass(frozen=True)
class LinkedAccount:
    user_id: str
    account_id: str
    bank_id: str
    provider: str
    provider_account_uid: str
    holder_name: str | None
    iban_masked: str | None
    currency: str | None
    product: str | None
    consent_valid_until: datetime | None


def skipped_currencies(session: dict) -> list[str]:
    """The currency of every account of the session that is not linked (see accounts_from_session)."""
    return [
        str(account.get("currency"))
        for account in session.get("accounts", [])
        if account.get("currency") != LINKED_CURRENCY
    ]


def accounts_from_session(session: dict, user_id: str) -> list[LinkedAccount]:
    """Pure mapping, unit tested. account_id = '<bank>-<last4>' so it is stable across re-consent;
    the bank is the one the session was made with (its aspsp). Only euro accounts are linked: the
    app has no FX (BACKLOG, parked), so a pocket in another currency, or a multi-currency account
    that Enable Banking reports as "XXX", would be summed as euros. skipped_currencies names them."""
    bank_id = bank_for_aspsp(session["aspsp"]).bank_id
    valid_until = session.get("access", {}).get("valid_until")
    consent_until = datetime.fromisoformat(valid_until) if valid_until else None
    out = []
    for account in session.get("accounts", []):
        if account.get("currency") != LINKED_CURRENCY:
            continue
        iban = (account.get("account_id") or {}).get("iban") or ""
        last4 = iban[-4:] if iban else account["uid"][:8]
        out.append(
            LinkedAccount(
                user_id=user_id,
                account_id=f"{bank_id.lower()}-{last4}",
                bank_id=bank_id,
                provider=Provider.ENABLE_BANKING,
                provider_account_uid=account["uid"],
                holder_name=account.get("name"),
                iban_masked=last4 if iban else None,
                currency=account.get("currency"),
                product=account.get("product"),
                consent_valid_until=consent_until,
            )
        )
    account_ids = [account.account_id for account in out]
    shared = sorted({account_id for account_id in account_ids if account_ids.count(account_id) > 1})
    if shared:
        # the merge below would write one account over the other
        raise ValueError(f"accounts of one session share an account_id: {shared}")
    return out


def register_session(
    bq: bigquery.Client, project: str, session: dict, user_id: str
) -> list[LinkedAccount]:
    """Upsert the user and every linked account of the session with consent_status = active."""
    accounts = accounts_from_session(session, user_id)
    now = datetime.now(UTC)
    bq.query(
        f"""
        merge `{project}.core.users` u using (select @user_id as user_id) s on u.user_id = s.user_id
        when not matched then insert (user_id, created_at) values (s.user_id, @now)
        """,
        job_config=bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("user_id", "STRING", user_id),
                bigquery.ScalarQueryParameter("now", "TIMESTAMP", now),
            ]
        ),
    ).result()
    for account in accounts:
        bq.query(
            f"""
            merge `{project}.core.accounts` t
            using (select @user_id as user_id, @account_id as account_id) s
            on t.user_id = s.user_id and t.account_id = s.account_id
            when matched then update set
                provider_account_uid = @uid, holder_name = @holder, iban_masked = @iban4,
                currency = @currency, product = @product, consent_valid_until = @valid_until,
                consent_status = 'active', updated_at = @now
            when not matched then insert
                (user_id, account_id, bank_id, provider, provider_account_uid, holder_name, iban_masked,
                 currency, product, consent_valid_until, consent_status, last_synced_at, updated_at)
            values
                (@user_id, @account_id, @bank_id, @provider, @uid, @holder, @iban4,
                 @currency, @product, @valid_until, 'active', null, @now)
            """,
            job_config=bigquery.QueryJobConfig(
                query_parameters=[
                    bigquery.ScalarQueryParameter("user_id", "STRING", account.user_id),
                    bigquery.ScalarQueryParameter("account_id", "STRING", account.account_id),
                    bigquery.ScalarQueryParameter("bank_id", "STRING", account.bank_id),
                    bigquery.ScalarQueryParameter("provider", "STRING", account.provider),
                    bigquery.ScalarQueryParameter("uid", "STRING", account.provider_account_uid),
                    bigquery.ScalarQueryParameter("holder", "STRING", account.holder_name),
                    bigquery.ScalarQueryParameter("iban4", "STRING", account.iban_masked),
                    bigquery.ScalarQueryParameter("currency", "STRING", account.currency),
                    bigquery.ScalarQueryParameter("product", "STRING", account.product),
                    bigquery.ScalarQueryParameter(
                        "valid_until", "TIMESTAMP", account.consent_valid_until
                    ),
                    bigquery.ScalarQueryParameter("now", "TIMESTAMP", now),
                ]
            ),
        ).result()
    return accounts


def active_accounts(bq: bigquery.Client, project: str) -> list[dict]:
    rows = bq.query(
        f"""
        select user_id, account_id, bank_id, provider, provider_account_uid, holder_name,
               consent_valid_until, last_synced_at
        from `{project}.core.accounts`
        where consent_status = 'active' and provider = 'enable_banking'
        order by account_id
        """
    ).result()
    return [dict(row) for row in rows]

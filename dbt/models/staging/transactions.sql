{{ config(unique_key='transaction_id', partition_by={'field': 'booking_date', 'data_type': 'date'}) }}

-- Union of providers into the normalized contract (SPEC section 5, staging.transactions).
-- Both branches read a JSON column shaped like finance_tracker.contract.Transaction:
-- raw.eb_transactions.normalized (adapter output; payload keeps the raw Enable Banking row)
-- and raw.csv_transactions.payload (CSV adapter output).

with eb as (
    select
        'enable_banking' as provider,
        json_value(normalized, '$.user_id') as user_id,
        json_value(normalized, '$.account_id') as account_id,
        json_value(normalized, '$.bank_id') as bank_id,
        entry_reference,
        cast(null as int64) as row_number,
        date(json_value(normalized, '$.booking_date')) as booking_date,
        date(json_value(normalized, '$.value_date')) as value_date,
        cast(json_value(normalized, '$.amount') as numeric) as amount,
        json_value(normalized, '$.currency') as currency,
        json_value(normalized, '$.status') as status,
        json_value(normalized, '$.counterparty_name') as counterparty_name,
        json_value(normalized, '$.counterparty_iban') as counterparty_iban,
        json_value(normalized, '$.remittance_info') as remittance_info,
        json_value(normalized, '$.bank_transaction_code') as bank_transaction_code,
        concat(account_uid, '/', entry_reference) as raw_ref,
        ingested_at
    from {{ source('raw', 'eb_transactions') }}
    {% if is_incremental() %}
    where ingested_at > (select coalesce(max(ingested_at), timestamp('1970-01-01')) from {{ this }})
    {% endif %}
),

csv as (
    select
        'csv' as provider,
        json_value(payload, '$.user_id') as user_id,
        json_value(payload, '$.account_id') as account_id,
        json_value(payload, '$.bank_id') as bank_id,
        json_value(payload, '$.entry_reference') as entry_reference,
        row_number,
        date(json_value(payload, '$.booking_date')) as booking_date,
        date(json_value(payload, '$.value_date')) as value_date,
        cast(json_value(payload, '$.amount') as numeric) as amount,
        json_value(payload, '$.currency') as currency,
        coalesce(json_value(payload, '$.status'), 'booked') as status,
        json_value(payload, '$.counterparty_name') as counterparty_name,
        json_value(payload, '$.counterparty_iban') as counterparty_iban,
        json_value(payload, '$.remittance_info') as remittance_info,
        json_value(payload, '$.bank_transaction_code') as bank_transaction_code,
        concat(source_file, '#', cast(row_number as string)) as raw_ref,
        ingested_at
    from {{ source('raw', 'csv_transactions') }}
    {% if is_incremental() %}
    where ingested_at > (select coalesce(max(ingested_at), timestamp('1970-01-01')) from {{ this }})
    {% endif %}
),

-- entered by hand in the app: no bank, no reference beyond the app's uuid, always booked
manual as (
    select
        'manual' as provider,
        user_id,
        'manual' as account_id,
        'MANUAL' as bank_id,
        transaction_ref as entry_reference,
        cast(null as int64) as row_number,
        booking_date,
        booking_date as value_date,
        amount,
        currency,
        'booked' as status,
        counterparty_name,
        cast(null as string) as counterparty_iban,
        remittance_info,
        cast(null as string) as bank_transaction_code,
        concat('manual/', transaction_ref) as raw_ref,
        created_at as ingested_at
    from {{ source('raw', 'manual_transactions') }}
    {% if is_incremental() %}
    where created_at > (select coalesce(max(ingested_at), timestamp('1970-01-01')) from {{ this }})
    {% endif %}
),

unioned as (
    select * from eb
    union all
    select * from csv
    union all
    select * from manual
),

-- A pending row is re-ingested when the bank still reports it; the latest ingest wins, so
-- the booked version supersedes the pending one under the same entry_reference.
deduped as (
    select * from unioned
    qualify row_number() over (
        partition by provider, account_id, coalesce(entry_reference, cast(row_number as string))
        order by ingested_at desc
    ) = 1
)

select
    case
        when entry_reference is not null
            then to_hex(sha256(concat(provider, '|', account_id, '|', entry_reference)))
        else to_hex(sha256(concat(
            account_id, '|', cast(booking_date as string), '|', cast(amount as string), '|',
            coalesce(counterparty_name, ''), '|', coalesce(remittance_info, ''), '|',
            cast(row_number as string))))
    end as transaction_id,
    user_id,
    account_id,
    bank_id,
    provider,
    booking_date,
    value_date,
    amount,
    currency,
    if(amount < 0, 'debit', 'credit') as direction,
    status,
    counterparty_name,
    {{ normalize_counterparty('counterparty_name') }} as counterparty_name_norm,
    counterparty_iban,
    remittance_info,
    bank_transaction_code,
    raw_ref,
    ingested_at
from deduped

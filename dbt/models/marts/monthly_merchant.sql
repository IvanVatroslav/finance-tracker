-- merchants per month with totals, counts, rank and is_new_this_month (SPEC marts.monthly_merchant)

with base as (
    select
        user_id, month, merchant_key, any_value(merchant_display) as merchant_display,
        any_value(category_id) as category_id,
        sum(spend_net) as total, sum(spend) as total_gross, sum(refund) as refunds,
        countif(spend > 0) as txn_count, max(booking_date) as last_seen
    from {{ ref('transactions_enriched') }}
    -- private persons are not merchants (owner, 2026-09-21); they stay in the people category
    where (spend > 0 or refund > 0) and merchant_key is not null and not is_person
    group by 1, 2, 3
)

select
    *,
    min(month) over (partition by user_id, merchant_key) = month as is_new_this_month,
    row_number() over (partition by user_id, month order by total desc) as rank_in_month
from base

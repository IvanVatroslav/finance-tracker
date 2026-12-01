-- subscription-like merchants (Pretplate, Naknade, Stanovanje i režije) charged in at least 3 of the
-- last 4 complete months with amount variance under 15% (SPEC marts.recurring). Per-charge amount is
-- the monthly total / count, so a merchant billed twice a month still qualifies if each charge is stable.

with window_months as (
    select month
    from unnest(generate_date_array(
        date_sub(date_trunc(current_date(), month), interval 4 month),
        date_sub(date_trunc(current_date(), month), interval 1 month),
        interval 1 month)) as month
),

per_month as (
    select mm.user_id, mm.merchant_key, mm.merchant_display, mm.category_id, mm.month,
           mm.total, mm.txn_count, mm.last_seen
    from {{ ref('monthly_merchant') }} mm
    join window_months using (month)
    -- recurring means subscription-like (owner, 2026-09-24): a weekly Lidl is not a price change;
    -- a netted month can go negative
    where mm.category_id in ('subscriptions', 'fees', 'housing_utilities') and mm.total > 0
),

stats as (
    select
        user_id, merchant_key,
        any_value(merchant_display) as merchant_display,
        any_value(category_id) as category_id,
        count(*) as months_present,
        avg(total) as expected_amount,
        safe_divide(stddev_pop(total), nullif(avg(total), 0)) as amount_cv,
        max(last_seen) as last_seen,
        avg(txn_count) as charges_per_month
    from per_month
    group by 1, 2
)

select
    *,
    'monthly' as cadence,
    last_seen < date_sub(date_trunc(current_date(), month), interval 1 month) as missing_last_month
from stats
where months_present >= 3 and amount_cv is not null and amount_cv < 0.15

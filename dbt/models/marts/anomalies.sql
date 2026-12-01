-- Two kinds in one table (SPEC marts.anomalies):
--   transaction: a spend above the category's p95 over the trailing 6 months
--   category:    a month more than 40% over the category's 3-month average (and at least 20 EUR)

with recent as (
    select *
    from {{ ref('transactions_enriched') }}
    where spend > 0 and not is_refund and not is_one_off
      and booking_date >= date_sub(current_date(), interval 6 month)
),

p95 as (
    select user_id, category_id, approx_quantiles(spend, 100)[offset(95)] as p95_spend, count(*) as n
    from recent
    group by 1, 2
    having count(*) >= 10
),

txn_anomalies as (
    select
        'transaction' as kind,
        r.user_id,
        r.month,
        r.category_id,
        r.category_name,
        r.transaction_id,
        r.booking_date,
        r.merchant_display,
        r.merchant_key,
        r.spend as amount,
        p.p95_spend as reference_amount,
        format('%.2f above the 6-month p95 of %.2f for %s', r.spend, p.p95_spend, r.category_name) as reason
    from recent r
    join p95 p using (user_id, category_id)
    where r.spend > p.p95_spend
      and r.booking_date >= date_sub(date_trunc(current_date(), month), interval 1 month)
),

cat_anomalies as (
    select
        'category' as kind,
        user_id,
        month,
        category_id,
        category_name,
        cast(null as string) as transaction_id,
        cast(null as date) as booking_date,
        cast(null as string) as merchant_display,
        cast(null as string) as merchant_key,
        total_regular as amount,
        avg_3m as reference_amount,
        format('%s is %.0f%% over its 3-month average (%.2f vs %.2f)', category_name,
               100 * safe_divide(total_regular - avg_3m, avg_3m), total_regular, avg_3m) as reason
    from {{ ref('monthly_category') }}
    where avg_3m is not null and avg_3m >= 20 and total_regular > 1.4 * avg_3m
      and month >= date_sub(date_trunc(current_date(), month), interval 1 month)
)

select * from txn_anomalies
union all
select * from cat_anomalies

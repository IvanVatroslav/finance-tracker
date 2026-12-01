-- per month and category: spend, count, delta vs previous month and vs 3-month average
-- (SPEC marts.monthly_category). A month x category spine makes zero months explicit so the
-- deltas are right for categories that skip months. A one-off counts in total, not in the deltas.

with base as (
    select user_id, month, category_id, category_name, sum(spend_net) as total, sum(spend) as total_gross, sum(refund) as refunds, sum(income) as income_total, count(*) as txn_count,
        sum(if(is_one_off, 0, spend_net)) as total_regular
    from {{ ref('transactions_enriched') }}
    where not is_transfer
    group by 1, 2, 3, 4
),

months as (
    select user_id, month
    from unnest((select generate_date_array(min(month), max(month), interval 1 month) from base)) as month
    cross join (select distinct user_id from base)
),

cats as (
    select distinct user_id, category_id, category_name from base
),

spine as (
    select m.user_id, m.month, c.category_id, c.category_name
    from months m
    join cats c using (user_id)
),

filled as (
    select
        s.user_id, s.month, s.category_id, s.category_name,
        coalesce(b.total, 0) as total,
        coalesce(b.total_gross, 0) as total_gross,
        coalesce(b.refunds, 0) as refunds,
        coalesce(b.income_total, 0) as income_total,
        coalesce(b.txn_count, 0) as txn_count,
        coalesce(b.total_regular, 0) as total_regular
    from spine s
    left join base b using (user_id, month, category_id)
)

select
    *,
    total_regular - lag(total_regular) over w as delta_vs_prev_month,
    total_regular - avg(total_regular) over (partition by user_id, category_id order by month rows between 3 preceding and 1 preceding) as delta_vs_3m_avg,
    avg(total_regular) over (partition by user_id, category_id order by month rows between 3 preceding and 1 preceding) as avg_3m,
    safe_divide(total, sum(total) over (partition by user_id, month)) as share_of_month
from filled
window w as (partition by user_id, category_id order by month)

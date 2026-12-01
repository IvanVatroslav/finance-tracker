-- income, outflow, net, savings rate, transfer volume per month (SPEC marts.monthly_summary).
-- A one-off (a car) stays in outflow and net; the comparisons and averages use the regular part.

with m as (
    select
        user_id,
        month,
        sum(income) as income,
        sum(spend_net) as outflow,
        sum(spend) as outflow_gross,
        sum(refund) as refunds,
        sum(if(is_one_off, spend_net, 0)) as one_off,
        sum(if(is_transfer, abs(amount), 0)) as transfer_volume,
        countif(not is_transfer) as txn_count,
        countif(status = 'pending') as pending_count,
        countif(category_id = 'other' and not is_transfer) as uncategorized_count,
        sum(if(category_id = 'other', spend_net, 0)) as uncategorized_spend
    from {{ ref('transactions_enriched') }}
    group by 1, 2
)

select
    *,
    income - outflow as net,
    income - (outflow - one_off) as net_regular,
    safe_divide(income - outflow, nullif(income, 0)) as savings_rate,
    safe_divide(uncategorized_spend, nullif(outflow, 0)) as uncategorized_share,
    lag(outflow - one_off) over (partition by user_id order by month) as outflow_prev_month,
    avg(outflow - one_off) over (partition by user_id order by month rows between 3 preceding and 1 preceding) as outflow_avg_3m,
    lag(income) over (partition by user_id order by month) as income_prev_month
from m

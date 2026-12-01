-- Money on the bank accounts at the end of every month (SPEC "balance history", BACKLOG data 5):
-- the latest balance the bank reported, walked back with the booked bank rows after each month
-- end. Manual entries never touch a balance; no balance is stored before 2026-09-20, so earlier
-- months are reconstructions.

with latest as (
    select
        a.user_id,
        a.account_id,
        cast(json_value(b.payload, '$.balance_amount.amount') as numeric) as amount,
        b.as_of
    from {{ source('raw', 'eb_balances') }} b
    join {{ source('core', 'accounts') }} a on a.provider_account_uid = b.account_uid
    where json_value(b.payload, '$.balance_amount.currency') = 'EUR'
      and not coalesce(a.hidden, false)
    qualify row_number() over (partition by b.account_uid order by b.as_of desc) = 1
),

current_balance as (
    select user_id, sum(amount) as balance, max(as_of) as as_of
    from latest
    group by user_id
),

months as (
    select distinct user_id, month from {{ ref('monthly_summary') }}
),

after_month as (
    select
        m.user_id,
        m.month,
        coalesce(sum(t.amount), 0) as booked_after
    from months m
    left join {{ ref('transactions') }} t
        on t.user_id = m.user_id
        and t.provider != 'manual'
        and t.status = 'booked'
        and t.booking_date >= date_add(m.month, interval 1 month)
    group by 1, 2
)

select
    a.user_id,
    a.month,
    round(c.balance - a.booked_after, 2) as balance_end,
    round(c.balance - a.booked_after
        - lag(c.balance - a.booked_after) over (partition by a.user_id order by a.month), 2) as change_in_month,
    c.as_of as balance_as_of
from after_month a
join current_balance c using (user_id)

-- staging + merchant + final category (SPEC section 5, marts.transactions_enriched).
-- Precedence: manual override on the transaction > internal transfer between own accounts >
-- manual merchant decision ("apply to all from this merchant", core.merchants source=manual) >
-- rule > LLM merchant with confidence >= 0.6 > 'other' (under the floor: suggested_category_id).
-- is_recurring lives in marts.recurring (join on merchant_key) to avoid a circular dependency.
-- Superseded rows (a pending PBZ booked under a new reference) are skipped, or they count twice.

with t as (
    select * from {{ ref('transactions') }}
    where status != 'superseded'
),

rule_match as (
    select
        t.transaction_id,
        r.merchant_key,
        r.category_id,
        r.display_name,
        r.group_as_merchant
    from t
    join {{ ref('merchant_rules') }} r
        on t.counterparty_name_norm is not null
        and regexp_contains(t.counterparty_name_norm, r.pattern)
    qualify row_number() over (partition by t.transaction_id order by r.priority desc, r.rule_id) = 1
),

-- one row per merchant: a manual decision beats the model, the newest row of each kind wins
merchants as (
    select merchant_key, display_name, category_id, source, confidence
    from {{ source('core', 'merchants') }}
    qualify row_number() over (
        partition by merchant_key order by if(source = 'manual', 1, 0) desc, classified_at desc
    ) = 1
),

overrides as (
    select transaction_id, category_id
    from {{ source('core', 'category_overrides') }}
    qualify row_number() over (partition by transaction_id order by set_at desc) = 1
),

-- A card refund descriptor carries the merchant name cut to 20 characters ("GOTHNROCK.COM VILNIU"),
-- so it rarely equals the purchase's name. Link such a credit to the latest debit of the same user
-- in the previous 120 days whose name starts with it: the refund then takes that merchant and
-- category and nets against it.
refund_link as (
    select
        c.transaction_id,
        d.counterparty_name_norm as purchase_norm
    from t c
    join t d
        on d.user_id = c.user_id
        and d.amount < 0
        and d.counterparty_name_norm != c.counterparty_name_norm
        and starts_with(d.counterparty_name_norm, c.counterparty_name_norm)
        and d.booking_date between date_sub(c.booking_date, interval 120 day) and c.booking_date
    where c.amount > 0
      and regexp_contains(c.counterparty_name, r'(?i)^povrat (trans\.|pos)')
      and c.counterparty_name_norm is not null
    qualify row_number() over (partition by c.transaction_id order by d.booking_date desc) = 1
),

own_accounts as (
    select distinct user_id, iban_masked
    from {{ source('core', 'accounts') }}
    where iban_masked is not null
),

-- money moving between the user's own accounts: the counterparty IBAN is one of theirs, or the
-- bank says so itself. Revolut books a top-up as TOPUP with no counterparty at all (seen
-- 2026-10-01), so the IBAN match alone would count it as income.
internal as (
    select distinct t.transaction_id
    from t
    left join own_accounts oa
        on oa.user_id = t.user_id
        and t.counterparty_iban is not null
        and ends_with(t.counterparty_iban, oa.iban_masked)
    where oa.iban_masked is not null
       or (t.bank_id = 'REVOLUT' and t.bank_transaction_code = 'TOPUP')
),

-- the linked purchase's rule match and merchant row, so the refund inherits them
purchase as (
    select
        rl.transaction_id,
        rl.purchase_norm,
        prm.merchant_key as rule_merchant_key,
        prm.category_id as rule_category_id,
        prm.group_as_merchant as rule_group,
        coalesce(pm.display_name, if(prm.group_as_merchant, prm.display_name, null)) as purchase_display,
        pm.category_id as merchant_category_id,
        pm.source as merchant_source,
        pm.confidence as merchant_confidence
    from refund_link rl
    left join {{ ref('merchant_rules') }} prm
        on regexp_contains(rl.purchase_norm, prm.pattern)
    left join merchants pm
        on pm.merchant_key = coalesce(if(prm.group_as_merchant, prm.merchant_key, null), rl.purchase_norm)
    qualify row_number() over (partition by rl.transaction_id order by prm.priority desc, prm.rule_id) = 1
),

enriched as (
    select
        t.*,
        -- brand rules group many terminals under one merchant; generic rules (restaurants,
        -- clinics) only decide the category and keep the real counterparty as the merchant;
        -- a linked refund takes the purchase's merchant
        coalesce(
            if(rm.group_as_merchant, rm.merchant_key, null),
            if(pu.rule_group, pu.rule_merchant_key, null),
            pu.purchase_norm,
            t.counterparty_name_norm
        ) as merchant_key,
        -- an IBAN never reaches the screen (bank fee descriptors carry the owner's accounts)
        regexp_replace(coalesce(
            if(pu.transaction_id is not null, concat('Povrat: ', coalesce(pu.purchase_display, initcap(pu.purchase_norm))), null),
            m.display_name,
            if(rm.group_as_merchant, rm.display_name, null),
            -- original casing, minus the card-terminal prefixes the normalizer strips; a card
            -- refund descriptor ("POVRAT TRANS. 009ODOBRENJE-AMAZON...") reads as "Povrat: Amazon..."
            trim(regexp_replace(
                regexp_replace(t.counterparty_name, r'(?i)^(rezervacija pos pla[ćc]anje|pbz pos|pos|atm|kartica|card)\s+', ''),
                r'(?i)^povrat (trans\.|pos) ?\d*odobrenje-\s*', 'Povrat: '))
        ), r'HR[0-9]{2}[0-9]{17}', 'HR··') as merchant_display,
        it.transaction_id is not null and coalesce(rm.category_id, '') != 'fees' as is_internal_transfer,
        -- a bank transfer to or from a private person (owner decision 2026-09-21: category
        -- 'people', usually splitting a bill; kept out of the merchant marts)
        it.transaction_id is null and rm.category_id is null and m.category_id is null
            and {{ is_private_person('t.counterparty_name_norm', 't.counterparty_iban') }}
            as is_person,
        coalesce(
            o.category_id,
            -- a rule that names a fee wins over "own IBAN = transfer" (the PBZ account fee
            -- carries the owner's IBAN in its descriptor but is spending)
            if(rm.category_id = 'fees', 'fees', null),
            if(it.transaction_id is not null, 'transfers', null),
            if(m.source = 'manual', m.category_id, null),
            rm.category_id,
            if({{ is_private_person('t.counterparty_name_norm', 't.counterparty_iban') }}, 'people', null),
            if(m.source = 'llm' and m.confidence >= 0.6, m.category_id, null),
            -- a linked refund: the purchase's category (rule, or model above the floor)
            pu.rule_category_id,
            if(pu.merchant_source = 'manual' or (pu.merchant_source = 'llm' and pu.merchant_confidence >= 0.6), pu.merchant_category_id, null),
            'other'
        ) as category_id,
        case
            when o.category_id is not null then 'override'
            when it.transaction_id is not null then 'internal'
            when m.source = 'manual' then 'manual'
            when rm.category_id is not null then 'rule'
            when {{ is_private_person('t.counterparty_name_norm', 't.counterparty_iban') }} then 'person'
            when m.source = 'llm' and m.confidence >= 0.6 then 'llm'
            when pu.rule_category_id is not null then 'rule'
            when pu.merchant_source = 'manual' or (pu.merchant_source = 'llm' and pu.merchant_confidence >= 0.6) then coalesce(pu.merchant_source, 'llm')
            else 'none'
        end as category_source,
        -- what the model thought when it was not sure enough to decide
        if(
            o.category_id is null and it.transaction_id is null and m.source = 'llm'
            and (m.confidence < 0.6 or m.confidence is null) and rm.category_id is null
            and m.category_id != 'other',
            m.category_id, null
        ) as suggested_category_id,
        m.confidence as merchant_confidence
    from t
    left join rule_match rm using (transaction_id)
    left join merchants m
        on m.merchant_key = coalesce(if(rm.group_as_merchant, rm.merchant_key, null), t.counterparty_name_norm)
    left join overrides o using (transaction_id)
    left join purchase pu using (transaction_id)
    left join internal it using (transaction_id)
),

-- Keks Pay money a friend sent back for a bill the user paid, as the user confirmed it in the app
-- (core.settlement_links, owner 2026-09-22): the credit takes the bill's merchant and category, so
-- it nets against the restaurant instead of Osobe. Same rule as queries.apply_settlements.
settlements as (
    select credit_transaction_id as transaction_id, bill_transaction_id
    from {{ source('core', 'settlement_links') }}
    qualify row_number() over (partition by credit_transaction_id order by decided_at desc) = 1
),

settled as (
    select
        e.* replace (
            coalesce(b.merchant_key, e.merchant_key) as merchant_key,
            if(b.transaction_id is not null, concat('Vraćeno: ', b.merchant_display), e.merchant_display) as merchant_display,
            coalesce(b.category_id, e.category_id) as category_id,
            if(b.transaction_id is not null, 'settlement', e.category_source) as category_source,
            e.is_person and b.transaction_id is null as is_person
        ),
        b.transaction_id is not null as is_settlement
    from enriched e
    left join settlements s using (transaction_id)
    left join enriched b
        on b.transaction_id = s.bill_transaction_id
        and b.user_id = e.user_id
        and (e.merchant_key = 'keks_person' or regexp_contains(e.remittance_info, r'(?i)keks pay\s*[-–]'))
        and e.amount > 0
),

-- A credit from a merchant we paid in the previous 90 days is a refund, not income: it reduces
-- that merchant's and category's spend (matched on merchant_key so grouped brands line up).
-- Keks Pay money in (merchant keks_person) is friends settling a bill (owner, 2026-09-21): always
-- a refund against people spend, never income. A plain transfer from a person is a refund only
-- under the same 90-day rule; otherwise it is income (family support and the like).
with_flags as (
    select
        e.*,
        c.name as category_name,
        coalesce(c.is_transfer, false) or e.is_internal_transfer as is_transfer,
        coalesce(c.is_income, false) as is_income,
        date_trunc(e.booking_date, month) as month,
        e.amount > 0
            and not (coalesce(c.is_transfer, false) or e.is_internal_transfer)
            and not coalesce(c.is_income, false)
            and (
                e.merchant_key = 'keks_person'
                or e.is_settlement
                or (
                    e.merchant_key is not null
                    and exists (
                        select 1 from enriched d
                        where d.user_id = e.user_id
                          and d.merchant_key = e.merchant_key
                          and d.amount < 0
                          and d.booking_date between date_sub(e.booking_date, interval 90 day) and e.booking_date
                    )
                )
            ) as is_refund
    from settled e
    left join {{ ref('categories_all') }} c using (category_id)
),

-- "Jednokratni trošak" (owner, 2026-09-23): counts in totals, not in averages and comparisons
one_off as (
    select user_id, transaction_id, is_one_off
    from {{ source('core', 'one_off_marks') }}
    qualify row_number() over (partition by user_id, transaction_id order by set_at desc) = 1
)

select
    f.*,
    coalesce(o.is_one_off, false) and f.amount < 0 and not f.is_transfer as is_one_off,
    -- spend, refund and income are positive numbers; spend_net = spend - refund for the UI and marts
    if(amount < 0 and not is_transfer, -amount, 0) as spend,
    if(is_refund, amount, 0) as refund,
    if(amount > 0 and not is_transfer and not is_refund, amount, 0) as income,
    if(amount < 0 and not is_transfer, -amount, 0) - if(is_refund, amount, 0) as spend_net
from with_flags f
left join one_off o using (user_id, transaction_id)

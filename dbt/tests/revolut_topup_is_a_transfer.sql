-- A Revolut top-up is the user's own money moving in: never income, never spend, whatever
-- category a later override gives it. Rows returned here are top-ups that count as either.
select transaction_id, category_id, category_source
from {{ ref('transactions_enriched') }}
where bank_id = 'REVOLUT'
  and bank_transaction_code = 'TOPUP'
  and (not is_transfer or income != 0 or spend != 0)

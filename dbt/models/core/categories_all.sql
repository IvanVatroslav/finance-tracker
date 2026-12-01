{{ config(materialized='view', schema='core') }}

-- The seeded taxonomy plus every user's own categories (core.user_categories, written by the app).
-- User categories are plain spending categories: never transfers, never income.
select category_id, parent_id, name, is_transfer, is_income, cast(null as string) as user_id
from {{ ref('categories') }}
union all
select category_id, cast(null as string) as parent_id, name, false as is_transfer, false as is_income, user_id
from {{ source('core', 'user_categories') }}

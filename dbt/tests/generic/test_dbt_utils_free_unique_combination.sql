{% test dbt_utils_free_unique_combination(model, combination) %}
    -- unique_combination_of_columns without pulling in dbt_utils for one test
    select {{ combination | join(', ') }}, count(*) as n
    from {{ model }}
    group by {{ combination | join(', ') }}
    having count(*) > 1
{% endtest %}

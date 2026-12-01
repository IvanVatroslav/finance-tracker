{% test positive(model, column_name) %}
    -- a measure that must be above zero (counts, expected amounts)
    select {{ column_name }} from {{ model }} where {{ column_name }} is null or {{ column_name }} <= 0
{% endtest %}

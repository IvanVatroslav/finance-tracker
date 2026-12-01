{% macro renormalize() %}
    {# After a normalize_counterparty change: rewrite counterparty_name_norm in place on every
       staging row. raw keeps only 90 days, so a --full-refresh of staging would lose history. #}
    {% set sql %}
        update {{ ref('transactions') }}
        set counterparty_name_norm = {{ normalize_counterparty('counterparty_name') }}
        where true
    {% endset %}
    {% do run_query(sql) %}
    {{ log("staging.transactions renormalized", info=True) }}
{% endmacro %}

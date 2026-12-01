{% macro generate_schema_name(custom_schema_name, node) -%}
    {#- prod writes to the plain datasets (staging, core, marts); every other target gets
        <target dataset>_<custom> so a dev run never touches the real tables. -#}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- elif target.name == 'prod' -%}
        {{ custom_schema_name | trim }}
    {%- else -%}
        {{ target.schema }}_{{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}

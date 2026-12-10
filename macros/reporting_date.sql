{#
    Single reference date for all reporting-date logic (stale, overdue,
    recent follow-up, days-in-stage). Driven by the `reporting_date` var:
      - set (default "2026-08-20")  -> that date
      - null                        -> current_date at run time
    Override per run: dbt build --vars '{reporting_date: "2026-07-31"}'
#}
{% macro reporting_date() -%}
    {%- set reporting_date = var('reporting_date', none) -%}
    {%- if reporting_date -%}
        cast('{{ reporting_date }}' as date)
    {%- else -%}
        current_date
    {%- endif -%}
{%- endmacro %}

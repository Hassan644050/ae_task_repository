{#
    Single reference date for all reporting-date logic (stale, overdue,
    recent follow-up, days-in-stage). Driven by the `reporting_date` var:
      - set (default "2026-08-20")  -> that date (a business-calendar date)
      - null                        -> today's date in business_timezone at run time
                                       (not the database's UTC date, which is already
                                       "tomorrow" between 8 PM and midnight in New York)
    Override per run: dbt build --vars '{reporting_date: "2026-07-31"}'
#}
{% macro reporting_date() -%}
    {%- set reporting_date = var('reporting_date', none) -%}
    {%- if reporting_date -%}
        cast('{{ reporting_date }}' as date)
    {%- else -%}
        {{ business_date(dbt.current_timestamp()) }}
    {%- endif -%}
{%- endmacro %}

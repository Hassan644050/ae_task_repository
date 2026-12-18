{#
    Time zone handling. The CRM exports naive timestamps in `source_timezone` (UTC);
    the client works in `business_timezone` (America/New_York).

      to_utc(col)         naive source timestamp -> timezone-aware UTC timestamp (staging)
      business_date(col)  timezone-aware timestamp -> calendar date in the business time zone

    All day-based rules (days in stage, recent follow-up, created date, "today") cut days
    with business_date(), so a 9 PM New York event is not counted on the next UTC day.
    Named zones handle daylight saving. Dispatched so Redshift uses convert_timezone().
#}

{% macro to_utc(col) -%}
    {{ return(adapter.dispatch('to_utc')(col)) }}
{%- endmacro %}

{% macro default__to_utc(col) -%}
    ({{ col }} at time zone '{{ var("source_timezone") }}')
{%- endmacro %}

{% macro redshift__to_utc(col) -%}
    cast(convert_timezone('{{ var("source_timezone") }}', 'UTC', {{ col }}) as timestamptz)
{%- endmacro %}


{% macro business_date(col) -%}
    {{ return(adapter.dispatch('business_date')(col)) }}
{%- endmacro %}

{% macro default__business_date(col) -%}
    cast(({{ col }} at time zone '{{ var("business_timezone") }}') as date)
{%- endmacro %}

{% macro redshift__business_date(col) -%}
    cast(convert_timezone('{{ var("business_timezone") }}', {{ col }}) as date)
{%- endmacro %}

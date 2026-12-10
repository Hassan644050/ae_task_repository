-- Calendar table (one row per day) required by MetricFlow, the dbt semantic layer engine.
-- Covers the source data period. dbt.date_spine is a cross-database macro (Postgres and Redshift).

with days as (

    {{ dbt.date_spine(
        datepart="day",
        start_date="cast('2026-01-01' as date)",
        end_date="cast('2027-01-01' as date)"
    ) }}

)

select cast(date_day as date) as date_day
from days

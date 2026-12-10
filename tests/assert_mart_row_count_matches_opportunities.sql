-- The mart must keep every opportunity exactly once (no rows lost or fanned out by joins).
-- Returns a row when the counts differ.

with counts as (

    select
        (select count(*) from {{ ref('stg_crm_opportunities') }})     as opportunity_count,
        (select count(*) from {{ ref('fct_sales_pipeline_health') }}) as mart_count

)

select *
from counts
where opportunity_count <> mart_count

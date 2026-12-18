-- One row per opportunity that has stage history: its latest stage,
-- the derived pipeline category, and days spent in that stage.

with stage_history as (

    select * from {{ ref('stg_opportunity_stage_history') }}

),

ranked as (

    select
        stage_history.*,
        -- stage_event_id breaks ties when two events share a timestamp (OPP-020).
        row_number() over (
            partition by opportunity_id
            order by stage_changed_at desc, stage_event_id desc
        ) as stage_rank
    from stage_history

)

select
    opportunity_id,
    stage_event_id   as latest_stage_event_id,
    stage_name       as latest_stage,
    stage_changed_at as latest_stage_changed_at,

    case
        when stage_name in ('New', 'Qualified', 'Proposal', 'Negotiation') then 'active'
        when stage_name = 'On Hold'     then 'on_hold'
        when stage_name = 'Closed Won'  then 'won'
        when stage_name = 'Closed Lost' then 'lost'
        else 'unknown'
    end as pipeline_category,

    -- Days counted on the New York calendar (business_timezone).
    {{ dbt.datediff(business_date("stage_changed_at"), reporting_date(), "day") }} as days_in_current_stage
from ranked
where stage_rank = 1

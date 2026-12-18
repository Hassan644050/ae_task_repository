with source as (

    select * from {{ ref('src_opportunity_stage_history') }}

)

select
    stage_event_id,
    trim(opportunity_id) as opportunity_id,
    trim(stage_name)     as stage_name,
    {{ to_utc("changed_at") }} as stage_changed_at  -- CRM exports UTC -> timezone-aware
from source

with source as (

    select * from {{ ref('src_crm_tasks') }}

)

select
    trim(task_id)        as task_id,
    trim(opportunity_id) as opportunity_id,
    trim(task_status)    as task_status,
    {{ to_utc("created_at") }}   as task_created_at,    -- CRM exports UTC -> timezone-aware
    due_date             as task_due_date,      -- calendar date, compared as-is
    {{ to_utc("completed_at") }} as task_completed_at,

    -- Open = status is not Completed. A null status counts as open (documented
    -- assumption); coalesce keeps nulls, a plain <> comparison would drop them.
    coalesce(trim(task_status), '') <> 'Completed' as is_open,
    coalesce(trim(task_status), '') = 'Completed'  as is_completed
from source
-- Tasks without an opportunity cannot be attributed to the pipeline (T025, T026).
where opportunity_id is not null

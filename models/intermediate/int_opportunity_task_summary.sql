-- One row per opportunity that has tasks: task counts and latest task activity,
-- all evaluated against the reporting date.

with tasks as (

    select * from {{ ref('stg_crm_tasks') }}

),

aggregated as (

    select
        opportunity_id,
        count(*) as task_count,
        sum(case when is_open then 1 else 0 end) as open_task_count,
        sum(
            case
                when is_open
                    and task_due_date is not null
                    and task_due_date < {{ reporting_date() }}
                then 1 else 0
            end
        ) as overdue_task_count,
        max(case when is_completed then task_completed_at end) as latest_task_completed_at,
        max(task_created_at) as latest_task_created_at
    from tasks
    group by opportunity_id

),

activity as (

    select
        aggregated.*,
        -- Latest completion when the opportunity has a completed task;
        -- otherwise fall back to the most recent task creation, regardless of status.
        coalesce(latest_task_completed_at, latest_task_created_at) as latest_task_activity_at
    from aggregated

)

select
    activity.*,
    -- Days counted on the New York calendar (business_timezone).
    {{ dbt.datediff(business_date("latest_task_activity_at"), reporting_date(), "day") }} as days_since_last_task_activity,
    case
        when {{ dbt.datediff(business_date("latest_task_activity_at"), reporting_date(), "day") }} <= 14
        then true else false
    end as has_recent_follow_up
from activity

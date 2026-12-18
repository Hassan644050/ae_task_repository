-- Sales pipeline health: one row per opportunity, with ownership, latest stage,
-- task activity, and the eligibility / stale / follow-up flags used by the
-- semantic layer and the follow-up dashboard.

-- Read access for the dashboard's read-only role, re-applied on every build because
-- dbt recreates the table. Set DASHBOARD_READER_ROLE (e.g. dashboard_reader) to enable;
-- unset = no grants, so the project still builds where that role does not exist.
{%- set dashboard_reader = env_var('DASHBOARD_READER_ROLE', '') %}
{{ config(grants={'select': [dashboard_reader] if dashboard_reader else []}) }}

with opportunities as (

    select * from {{ ref('stg_crm_opportunities') }}

),

sales_people as (

    select * from {{ ref('stg_sales_people') }}

),

latest_stage as (

    select * from {{ ref('int_opportunity_latest_stage') }}

),

task_summary as (

    select * from {{ ref('int_opportunity_task_summary') }}

),

joined as (

    select
        opportunities.opportunity_id,
        opportunities.opportunity_name,
        opportunities.owner_id,
        sales_people.employee_name as owner_name,
        sales_people.employee_role as owner_role,
        sales_people.is_active     as is_owner_active,
        sales_people.team_lead,
        opportunities.amount,
        opportunities.created_at,
        {{ business_date("opportunities.created_at") }} as created_date,  -- New York calendar date
        opportunities.is_test_record,

        latest_stage.latest_stage,
        -- No stage-history record -> unknown.
        coalesce(latest_stage.pipeline_category, 'unknown') as pipeline_category,
        latest_stage.latest_stage_changed_at,
        latest_stage.days_in_current_stage,

        -- No tasks -> zero counts and no recent follow-up.
        coalesce(task_summary.task_count, 0)         as task_count,
        coalesce(task_summary.open_task_count, 0)    as open_task_count,
        coalesce(task_summary.overdue_task_count, 0) as overdue_task_count,
        task_summary.latest_task_activity_at,
        task_summary.days_since_last_task_activity,
        coalesce(task_summary.has_recent_follow_up, false) as has_recent_follow_up
    from opportunities
    left join sales_people
        on opportunities.owner_id = sales_people.employee_id
    left join latest_stage
        on opportunities.opportunity_id = latest_stage.opportunity_id
    left join task_summary
        on opportunities.opportunity_id = task_summary.opportunity_id

),

eligibility as (

    select
        joined.*,
        -- An owner missing from sales people (E404) is neither active nor in an eligible role.
        case
            when not is_test_record
                and coalesce(is_owner_active, false)
                and owner_role in ('Sales Representative', 'Sales Manager')
                and pipeline_category = 'active'
            then true else false
        end as is_eligible
    from joined

),

follow_up as (

    select
        eligibility.*,
        case when is_eligible and days_in_current_stage > 14 then true else false end as is_stale,
        case when is_eligible and days_in_current_stage > 14 then true else false end as is_reason_stale,
        case when is_eligible and overdue_task_count > 0     then true else false end as is_reason_overdue_tasks,
        case when is_eligible and not has_recent_follow_up   then true else false end as is_reason_no_recent_activity
    from eligibility

)

select
    opportunity_id,
    opportunity_name,
    owner_id,
    owner_name,
    owner_role,
    is_owner_active,
    team_lead,
    amount,
    created_at,
    created_date,
    is_test_record,
    latest_stage,
    pipeline_category,
    latest_stage_changed_at,
    days_in_current_stage,
    task_count,
    open_task_count,
    overdue_task_count,
    latest_task_activity_at,
    days_since_last_task_activity,
    has_recent_follow_up,
    is_eligible,
    is_stale,
    is_reason_stale,
    is_reason_overdue_tasks,
    is_reason_no_recent_activity,
    case
        when is_reason_stale or is_reason_overdue_tasks or is_reason_no_recent_activity
        then true else false
    end as requires_follow_up,
    -- All applicable reasons, e.g. 'Stale stage; Overdue task(s)'. Null when no follow-up is required.
    nullif(
        trim(trailing '; ' from
            case when is_reason_stale              then 'Stale stage; '          else '' end
            || case when is_reason_overdue_tasks      then 'Overdue task(s); '      else '' end
            || case when is_reason_no_recent_activity then 'No recent follow-up; '  else '' end
        ),
        ''
    ) as follow_up_reason,
    {{ reporting_date() }} as reporting_date
from follow_up

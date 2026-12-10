-- Business-logic consistency of the mart flags. Returns failing rows.
--   - stale and follow-up flags only apply to eligible opportunities
--   - requires_follow_up is true exactly when at least one reason applies
--   - follow_up_reason is filled exactly when follow-up is required
--   - eligible opportunities always have an active category, active owner, valid role, and are not test records

select *
from {{ ref('fct_sales_pipeline_health') }}
where (is_stale and not is_eligible)
    or (requires_follow_up and not is_eligible)
    or (is_stale <> is_reason_stale)
    or (requires_follow_up <> (is_reason_stale or is_reason_overdue_tasks or is_reason_no_recent_activity))
    or (requires_follow_up and follow_up_reason is null)
    or (not requires_follow_up and follow_up_reason is not null)
    or (
        is_eligible
        and (
            is_test_record
            or pipeline_category <> 'active'
            or not coalesce(is_owner_active, false)
            or coalesce(owner_role, '') not in ('Sales Representative', 'Sales Manager')
        )
    )

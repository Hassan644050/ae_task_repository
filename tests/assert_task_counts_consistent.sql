-- Task counts must be non-negative and nested: overdue <= open <= total.
-- Returns failing rows.

select
    opportunity_id,
    task_count,
    open_task_count,
    overdue_task_count
from {{ ref('int_opportunity_task_summary') }}
where overdue_task_count < 0
    or open_task_count < 0
    or overdue_task_count > open_task_count
    or open_task_count > task_count

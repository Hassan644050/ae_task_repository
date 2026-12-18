"""Data access and metric definitions shared by the dashboard and the consistency check.

Each metric function mirrors one dbt semantic-layer metric defined in
models/marts/_marts_models.yml: same aggregation, same filter column.
check_metrics.py verifies they return the same values as `mf query`.
"""

import os

import pandas as pd
import psycopg2

MART = "marts.fct_sales_pipeline_health"

# Timestamps are stored timezone-aware (UTC); the client works in New York time.
# Keep in sync with the business_timezone var in dbt_project.yml.
DISPLAY_TIMEZONE = "America/New_York"


def fetch_pipeline() -> pd.DataFrame:
    """Load the whole mart (one row per opportunity) from Neon."""
    with psycopg2.connect(
        host=os.environ["NEON_HOST"],
        user=os.environ["NEON_USER"],
        password=os.environ["NEON_PASSWORD"],
        dbname=os.environ.get("NEON_DBNAME", "sale_opportunity_v1"),
        sslmode="require",
        connect_timeout=30,
    ) as conn, conn.cursor() as cur:
        cur.execute(f"select * from {MART} order by opportunity_id")
        columns = [col.name for col in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=columns)
    # numeric(18,2) arrives as Decimal; convert for charts and formatting.
    df["amount"] = pd.to_numeric(df["amount"])
    # Show every timestamp in New York time (ET), not UTC.
    for col in ["created_at", "latest_stage_changed_at", "latest_task_activity_at"]:
        df[col] = pd.to_datetime(df[col], utc=True).dt.tz_convert(DISPLAY_TIMEZONE)
    return df


def eligible_active_pipeline_amount(d: pd.DataFrame) -> float:
    """dbt: sum(amount) where is_eligible."""
    return d.loc[d["is_eligible"], "amount"].sum()


def stale_pipeline_amount(d: pd.DataFrame) -> float:
    """dbt: sum(amount) where is_stale."""
    return d.loc[d["is_stale"], "amount"].sum()


def stale_opportunity_count(d: pd.DataFrame) -> int:
    """dbt: count(opportunity_id) where is_stale."""
    return int(d["is_stale"].sum())


def stale_pipeline_rate(d: pd.DataFrame) -> float | None:
    """dbt ratio metric: stale_pipeline_amount / eligible_active_pipeline_amount."""
    denominator = eligible_active_pipeline_amount(d)
    return stale_pipeline_amount(d) / denominator if denominator else None


def pipeline_requiring_follow_up_amount(d: pd.DataFrame) -> float:
    """dbt: sum(amount) where requires_follow_up."""
    return d.loc[d["requires_follow_up"], "amount"].sum()


# Dashboard KPI name -> function, keyed by the dbt metric name.
METRICS = {
    "eligible_active_pipeline_amount": eligible_active_pipeline_amount,
    "stale_pipeline_amount": stale_pipeline_amount,
    "stale_pipeline_rate": stale_pipeline_rate,
    "stale_opportunity_count": stale_opportunity_count,
    "pipeline_requiring_follow_up_amount": pipeline_requiring_follow_up_amount,
}

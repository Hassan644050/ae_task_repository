"""Sales Pipeline Follow-up Dashboard.

Reads the dbt mart marts.fct_sales_pipeline_health from Neon PostgreSQL.
Every KPI uses the same filters as the dbt semantic-layer metrics.

Run from the project root with the environment loaded:
    set -a && source .env && set +a
    streamlit run dashboard/app.py
"""

import altair as alt
import pandas as pd
import streamlit as st

from metrics import (
    MART,
    eligible_active_pipeline_amount,
    fetch_pipeline,
    pipeline_requiring_follow_up_amount,
    stale_opportunity_count,
    stale_pipeline_amount,
    stale_pipeline_rate,
)

# Chart colours: stale is the highlighted series, the rest of the pipeline stays muted.
STALE_COLOR = "#eb6834"
NOT_STALE_COLOR = "#c9c8c2"
STAGE_ORDER = ["New", "Qualified", "Proposal", "Negotiation"]
LATE_STAGES = ["Proposal", "Negotiation"]

st.set_page_config(page_title="Sales Pipeline Follow-up", layout="wide")


@st.cache_data(ttl=600, show_spinner="Loading pipeline data from Neon...")
def load_pipeline() -> pd.DataFrame:
    """Cached for 10 minutes so the page does not query Neon on every interaction."""
    return fetch_pipeline()


def fmt_amount(value: float) -> str:
    return f"{value:,.0f}"


def fmt_compact(value: float) -> str:
    """1,070,000 -> 1.07M, 739,000 -> 739K (KPI cards stay readable on narrow screens)."""
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if abs(value) >= 1_000:
        return f"{value / 1_000:.0f}K"
    return f"{value:,.0f}"


def fmt_rate(value: float | None) -> str:
    return "–" if value is None else f"{value:.1%}"


# --- Page --------------------------------------------------------------------

df = load_pipeline()
reporting_date = df["reporting_date"].iloc[0]

st.title("Sales Pipeline Follow-up")
st.caption(
    f"Reporting date {reporting_date:%d %b %Y} · source `{MART}` (dbt) · "
    f"{len(df)} opportunities · times in New York time (ET)"
)

# KPI summary
eligible_count = int(df["is_eligible"].sum())
follow_up_count = int(df["requires_follow_up"].sum())

kpi = st.columns(5, border=True)
kpi[0].metric(
    "Eligible active pipeline",
    fmt_compact(eligible_active_pipeline_amount(df)),
    help=f"{fmt_amount(eligible_active_pipeline_amount(df))}. Not a test record, active owner, role Sales Representative or Sales Manager, "
    "pipeline category active. Null amounts ignored.",
)
kpi[1].metric(
    "Stale pipeline",
    fmt_compact(stale_pipeline_amount(df)),
    help=f"{fmt_amount(stale_pipeline_amount(df))}. Eligible opportunities whose latest stage change was more than 14 days "
    "before the reporting date.",
)
kpi[2].metric(
    "Stale pipeline rate",
    fmt_rate(stale_pipeline_rate(df)),
    help="Stale pipeline amount ÷ eligible active pipeline amount (amount-weighted).",
)
kpi[3].metric(
    "Stale opportunities",
    stale_opportunity_count(df),
    help=f"Number of stale opportunities, out of {eligible_count} eligible. "
    "Includes opportunities without an amount.",
)
kpi[4].metric(
    "Pipeline requiring follow-up",
    fmt_compact(pipeline_requiring_follow_up_amount(df)),
    help=f"{fmt_amount(pipeline_requiring_follow_up_amount(df))}. {follow_up_count} eligible opportunities that are stale, have overdue tasks, "
    "or have no task activity in the last 14 days.",
)

# Observations: numbers are computed from the data, so the text stays true for the current run.
eligible = df[df["is_eligible"]]
eligible_amount = eligible_active_pipeline_amount(df)
late = eligible[eligible["latest_stage"].isin(LATE_STAGES)]
late_share = eligible_active_pipeline_amount(late) / eligible_amount
late_avg_days = late["days_in_current_stage"].mean()
stale_deals = df[df["is_stale"]].sort_values("amount", ascending=False)
top_stale = stale_deals.head(2)
top_stale_share = top_stale["amount"].sum() / stale_pipeline_amount(df)
follow_up = df[df["requires_follow_up"]]
stale_and_overdue_share = (
    follow_up.loc[follow_up["is_reason_stale"] & follow_up["is_reason_overdue_tasks"], "amount"].sum()
    / pipeline_requiring_follow_up_amount(df)
)
missing_amount = int(df["amount"].isna().sum())
missing_owner = int(df["owner_name"].isna().sum())
unknown_stage = int((df["pipeline_category"] == "unknown").sum())
top_names = " and ".join(
    f"{r.opportunity_name} ({fmt_compact(r.amount)}, {r.days_in_current_stage} days in {r.latest_stage})"
    for r in top_stale.itertuples()
)

st.subheader("Observations")
obs_cols = st.columns(2, border=True)
obs_cols[0].markdown(
    f"""**Risk – late-stage deals are stalling.**
{late_share:.0%} of the eligible pipeline sits in Proposal or Negotiation, where deals have been in
their current stage for {late_avg_days:.0f} days on average. Two deals, {top_names}, make up
{top_stale_share:.0%} of the stale pipeline, and {stale_and_overdue_share:.0%} of the pipeline requiring
follow-up is both stale and has overdue tasks."""
)
obs_cols[1].markdown(
    f"""**Recommended action – weekly late-stage deal review.**
Sales Operations should review the follow-up queue with each team lead every week, starting with the
top rows: owners clear overdue tasks and record a dated next step, or close the deal. In parallel, fix
the CRM data gaps that hide pipeline: {missing_amount} opportunity without an amount,
{missing_owner} with an owner missing from the sales roster, and {unknown_stage} with a
non-standard stage."""
)

# Team-lead comparison and bottleneck view, side by side
chart_left, chart_right = st.columns(2, gap="large")

chart_left.subheader("Team-lead comparison")
chart_left.caption("Eligible active pipeline by team lead, split into stale and not stale. Label = stale pipeline rate.")

leads = pd.DataFrame(
    [
        {
            "team_lead": lead,
            "eligible_amount": eligible_active_pipeline_amount(group),
            "stale_amount": stale_pipeline_amount(group),
            "stale_rate": stale_pipeline_rate(group),
            "stale_count": stale_opportunity_count(group),
            "follow_up_amount": pipeline_requiring_follow_up_amount(group),
        }
        for lead, group in eligible.groupby("team_lead")
    ]
).sort_values("stale_rate", ascending=False)
leads["rate_label"] = leads["stale_rate"].map(lambda r: f"{fmt_rate(r)} stale")

# Long format: one row per team lead and segment, for the stacked bar.
segments = pd.concat(
    [
        leads.assign(segment="Stale", segment_amount=leads["stale_amount"]),
        leads.assign(segment="Not stale", segment_amount=leads["eligible_amount"] - leads["stale_amount"]),
    ]
)

lead_order = leads["team_lead"].tolist()
tooltip = [
    alt.Tooltip("team_lead:N", title="Team lead"),
    alt.Tooltip("segment:N", title="Segment"),
    alt.Tooltip("segment_amount:Q", title="Segment amount", format=",.0f"),
    alt.Tooltip("eligible_amount:Q", title="Eligible pipeline", format=",.0f"),
    alt.Tooltip("stale_amount:Q", title="Stale pipeline", format=",.0f"),
    alt.Tooltip("stale_rate:Q", title="Stale rate", format=".1%"),
    alt.Tooltip("stale_count:Q", title="Stale opportunities"),
    alt.Tooltip("follow_up_amount:Q", title="Requiring follow-up", format=",.0f"),
]

bars = (
    alt.Chart(segments)
    .mark_bar(size=24, stroke="white", strokeWidth=2)
    .encode(
        y=alt.Y("team_lead:N", sort=lead_order, title=None),
        x=alt.X(
            "segment_amount:Q",
            stack="zero",
            title="Eligible active pipeline amount",
            axis=alt.Axis(format="~s", tickCount=4, grid=False),
            scale=alt.Scale(domain=[0, leads["eligible_amount"].max() * 1.3]),
        ),
        color=alt.Color(
            "segment:N",
            scale=alt.Scale(domain=["Stale", "Not stale"], range=[STALE_COLOR, NOT_STALE_COLOR]),
            legend=alt.Legend(title=None, orient="top"),
        ),
        order=alt.Order("segment:N", sort="descending"),  # Stale segment first, from the baseline
        tooltip=tooltip,
    )
)
labels = (
    alt.Chart(leads)
    .mark_text(align="left", dx=6, fontSize=13)
    .encode(
        y=alt.Y("team_lead:N", sort=lead_order),
        x=alt.X("eligible_amount:Q"),
        text="rate_label:N",
    )
)
chart_left.altair_chart((bars + labels).properties(height=alt.Step(56)), width="stretch")

# Pipeline bottleneck view
chart_right.subheader("Pipeline bottleneck by stage")
chart_right.caption(
    "Eligible active pipeline by current stage, split into stale and not stale. "
    "Label = opportunities in stage and average days in current stage."
)

stages = pd.DataFrame(
    [
        {
            "latest_stage": stage,
            "eligible_amount": eligible_active_pipeline_amount(group),
            "stale_amount": stale_pipeline_amount(group),
            "opportunity_count": len(group),
            "stale_count": stale_opportunity_count(group),
            "avg_days_in_stage": group["days_in_current_stage"].mean(),
            "max_days_in_stage": group["days_in_current_stage"].max(),
        }
        for stage, group in eligible.groupby("latest_stage")
    ]
)
stages["stage_label"] = stages.apply(
    lambda r: f"{r.opportunity_count} {'opp' if r.opportunity_count == 1 else 'opps'} · "
    f"avg {r.avg_days_in_stage:.0f} days",
    axis=1,
)

stage_segments = pd.concat(
    [
        stages.assign(segment="Stale", segment_amount=stages["stale_amount"]),
        stages.assign(segment="Not stale", segment_amount=stages["eligible_amount"] - stages["stale_amount"]),
    ]
)

stage_tooltip = [
    alt.Tooltip("latest_stage:N", title="Stage"),
    alt.Tooltip("segment:N", title="Segment"),
    alt.Tooltip("segment_amount:Q", title="Segment amount", format=",.0f"),
    alt.Tooltip("eligible_amount:Q", title="Eligible pipeline", format=",.0f"),
    alt.Tooltip("opportunity_count:Q", title="Opportunities"),
    alt.Tooltip("stale_count:Q", title="Stale opportunities"),
    alt.Tooltip("avg_days_in_stage:Q", title="Avg days in stage", format=".0f"),
    alt.Tooltip("max_days_in_stage:Q", title="Max days in stage"),
]

stage_bars = (
    alt.Chart(stage_segments)
    .mark_bar(size=48, stroke="white", strokeWidth=2)
    .encode(
        x=alt.X("latest_stage:N", sort=STAGE_ORDER, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(
            "segment_amount:Q",
            stack="zero",
            title="Eligible active pipeline amount",
            axis=alt.Axis(format="~s", tickCount=5),
        ),
        color=alt.Color(
            "segment:N",
            scale=alt.Scale(domain=["Stale", "Not stale"], range=[STALE_COLOR, NOT_STALE_COLOR]),
            legend=alt.Legend(title=None, orient="top"),
        ),
        order=alt.Order("segment:N", sort="descending"),
        tooltip=stage_tooltip,
    )
)
stage_labels = (
    alt.Chart(stages)
    .mark_text(baseline="bottom", dy=-6, fontSize=13)
    .encode(
        x=alt.X("latest_stage:N", sort=STAGE_ORDER),
        y=alt.Y("eligible_amount:Q"),
        text="stage_label:N",
    )
)
chart_right.altair_chart((stage_bars + stage_labels).properties(height=280), width="stretch")

# Follow-up queue
queue = df[df["requires_follow_up"]].copy()
queue["reason_count"] = queue[
    ["is_reason_stale", "is_reason_overdue_tasks", "is_reason_no_recent_activity"]
].sum(axis=1)
# Priority: most reasons first, then largest amount (missing amounts last).
queue = queue.sort_values(["reason_count", "amount"], ascending=[False, False], na_position="last")
# Show each reason as its own tag instead of one long text.
queue["follow_up_reasons"] = queue["follow_up_reason"].str.split("; ")

st.subheader(f"Follow-up queue · {len(queue)} opportunities")
st.caption(
    "Eligible opportunities that require follow-up, ordered by number of reasons, then amount. "
    "Reasons: stale stage (> 14 days since last stage change), overdue task(s), "
    "no recent follow-up (no task activity in the last 14 days)."
)

st.dataframe(
    queue[
        [
            "opportunity_id",
            "opportunity_name",
            "owner_name",
            "team_lead",
            "latest_stage",
            "amount",
            "days_in_current_stage",
            "open_task_count",
            "overdue_task_count",
            "days_since_last_task_activity",
            "latest_task_activity_at",
            "follow_up_reasons",
        ]
    ],
    hide_index=True,
    width="stretch",
    height="content",  # show every row, no inner scrolling
    column_config={
        "opportunity_id": st.column_config.TextColumn("ID", width="small"),
        "opportunity_name": st.column_config.TextColumn("Opportunity"),
        "owner_name": st.column_config.TextColumn("Owner"),
        "team_lead": st.column_config.TextColumn("Team lead"),
        "latest_stage": st.column_config.TextColumn("Stage"),
        "amount": st.column_config.NumberColumn("Amount", format="localized", width="small"),
        "days_in_current_stage": st.column_config.NumberColumn("Stage days", width="small", help="Days in current stage"),
        "open_task_count": st.column_config.NumberColumn("Open", width="small", help="Open tasks"),
        "overdue_task_count": st.column_config.NumberColumn("Overdue", width="small", help="Overdue tasks"),
        "days_since_last_task_activity": st.column_config.NumberColumn("Idle days", width="small", help="Days since the last task activity"),
        "latest_task_activity_at": st.column_config.DatetimeColumn(
            "Last activity (ET)",
            format="D MMM, h:mm a",
            help="Latest task completion (or creation, if none completed), in New York time",
        ),
        "follow_up_reasons": st.column_config.ListColumn("Follow-up reasons", width="large"),
    },
)


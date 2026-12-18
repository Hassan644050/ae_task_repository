# Sales Pipeline Follow-up — dbt project

A governed dataset, semantic metrics, lineage, and a one-page dashboard that help
Sales Operations find active opportunities that need follow-up.

![Dashboard](docs/dashboard.png)

| Deliverable | Where |
|---|---|
| dbt models (staging → intermediate → mart) | [`models/`](models) · final mart [`fct_sales_pipeline_health`](models/marts/fct_sales_pipeline_health.sql) |
| Tests and documentation | YAML next to each layer, singular tests in [`tests/`](tests) |
| Semantic model and metrics | [`models/marts/_marts_models.yml`](models/marts/_marts_models.yml), time spine in [`models/utilities/`](models/utilities) |
| Exposure | [`models/marts/_exposures.yml`](models/marts/_exposures.yml) |
| Dashboard | [`dashboard/app.py`](dashboard/app.py) (Streamlit) · [PNG](docs/dashboard.png) · [PDF](docs/dashboard.pdf) |
| Validation | [`validation/VALIDATION.md`](validation/VALIDATION.md) and raw logs in [`validation/`](validation) |

---

## 1. Model design and final grain

**Final grain: one row per opportunity** (20 rows), enforced by `unique` + `not_null`
on `opportunity_id` and a test that the mart row count equals the opportunity count.

```
seeds (raw)            staging (views)                  intermediate (views)              marts (table)
src_crm_opportunities ─ stg_crm_opportunities ─────────────────────────────────────────┐
src_sales_people ────── stg_sales_people ──────────────────────────────────────────────┤
src_opportunity_stage_  stg_opportunity_stage_history ─ int_opportunity_latest_stage ──┼─ fct_sales_pipeline_health
  history                                                                              │        │
src_crm_tasks ───────── stg_crm_tasks ───────────────── int_opportunity_task_summary ──┘        ├─ semantic model + 5 metrics
                                                                                                └─ exposure: dashboard
```

![Lineage](docs/lineage_graph.jpg)

| Layer | Purpose |
|---|---|
| **Seeds** (`raw`) | The four CSVs loaded unchanged with explicit column types. Known quirks documented in [`seeds/_seeds.yml`](seeds/_seeds.yml). |
| **Staging** (`staging`) | Rename, trim, cast. `stg_crm_tasks` adds `is_open` / `is_completed` and drops the two tasks without an opportunity. |
| **Intermediate** (`intermediate`) | One-to-many data reduced to opportunity grain **before** joining: latest stage (+ pipeline category, days in stage) and task summary (open / overdue counts, latest activity, recent follow-up). |
| **Mart** (`marts`) | Opportunities left-joined to owner, latest stage, and task summary; derives eligibility, stale, follow-up flags, one flag per follow-up reason, and a combined reason text. |
| **Utilities** (`utilities`) | `metricflow_time_spine` (daily calendar for 2026) required by MetricFlow. |

All date logic uses one macro, [`reporting_date()`](macros/reporting_date.sql), driven by
the `reporting_date` var. Time zones are handled once in [`macros/timezone.sql`](macros/timezone.sql):
the CRM's UTC timestamps become timezone-aware in staging, and every day-based rule counts days
on the client's New York calendar. SQL is written to also run on Redshift: no `DISTINCT ON`,
`FILTER`, or `IS DISTINCT FROM`; dates via `dbt.datediff`; latest record via `row_number()`.

### Business rules as implemented

| Rule | Implementation |
|---|---|
| Pipeline category | New / Qualified / Proposal / Negotiation → `active`; On Hold → `on_hold`; Closed Won → `won`; Closed Lost → `lost`; anything else or no stage history → `unknown` |
| Eligible | not a test record **and** owner active **and** owner role Sales Representative or Sales Manager **and** category `active` |
| Stale | eligible **and** `reporting_date − latest stage change date > 14` days |
| Open task | `coalesce(task_status, '') <> 'Completed'` (a null status counts as open) |
| Overdue task | open **and** `due_date` not null **and** `due_date < reporting_date` |
| Latest task activity | latest `completed_at` if any task is completed, otherwise latest task `created_at` |
| Recent follow-up | latest task activity within 14 days of the reporting date (inclusive) |
| Requires follow-up | eligible **and** (stale **or** overdue tasks > 0 **or** no recent follow-up) |

## 2. Semantic model and metrics

Written in the **dbt 1.12 semantic-layer spec**: `semantic_model: true` on the mart,
`entity` / `dimension` on its columns, and metrics defined on the model (no separate measures).

- **Entity:** `opportunity` (primary, `opportunity_id`)
- **Default time dimension:** `created_date` (day)
- **Dimensions (15):** team lead, owner name/role/active, latest stage, pipeline category,
  eligibility, stale, recent follow-up, requires follow-up, the three reason flags, and the reason text

| Metric | Type | Definition | Value* |
|---|---|---|---|
| `eligible_active_pipeline_amount` | simple | `sum(amount)` where `is_eligible` | 1,070,000 |
| `stale_pipeline_amount` | simple | `sum(amount)` where `is_stale` | 739,000 |
| `stale_opportunity_count` | simple | `count(opportunity_id)` where `is_stale` | 6 |
| `stale_pipeline_rate` | ratio | `stale_pipeline_amount / eligible_active_pipeline_amount` | 0.691 |
| `pipeline_requiring_follow_up_amount` (task metric) | simple | `sum(amount)` where `requires_follow_up` | 849,000 |

\* Reporting date 2026-08-20.

## 3. Dashboard

A one-page Streamlit app reading `marts.fct_sales_pipeline_health`: KPI summary,
observations, team-lead comparison (stale vs. not stale, with stale rate), pipeline
bottleneck by stage (with opportunity count and average days in stage), and a follow-up
queue with all applicable reasons.

The dashboard's metric functions ([`dashboard/metrics.py`](dashboard/metrics.py)) use the
same filter columns as the semantic metrics. [`dashboard/check_metrics.py`](dashboard/check_metrics.py)
compares them with `mf query`, overall and per team lead: **20 / 20 comparisons match**.

**Observations** (computed from the data on the page):

1. **Risk – late-stage deals are stalling.** 75% of the eligible pipeline sits in Proposal or
   Negotiation, where deals have been in stage 32 days on average. Two deals (Wide World Importers
   300K, Fabrikam platform 210K) make up 69% of the stale pipeline, and 82% of the pipeline
   requiring follow-up is both stale and has overdue tasks.
2. **Recommended action – weekly late-stage deal review.** Sales Operations reviews the follow-up
   queue with each team lead weekly, starting with the top rows: owners clear overdue tasks and
   record a dated next step, or close the deal. In parallel, fix the CRM data gaps that hide
   pipeline (one opportunity without an amount, one owner missing from the roster, one
   non-standard stage).

## 4. Notable assumptions

Items 1–4 were sent to the hiring team as questions and are not yet answered; each default
lives in one place in the code so it can be changed easily.

| # | Assumption | Where |
|---|---|---|
| 1 | **Reporting date** is configurable; default `2026-08-20` (last activity in the data). Using today's date would make every opportunity stale. Override: `--vars '{reporting_date: "2026-07-31"}'`; `null` uses today's date in New York time. | `dbt_project.yml`, `reporting_date()` macro |
| 2 | **Current owner** is used; the data has one owner per opportunity and no ownership history. | mart join |
| 3 | **Null `task_status`** counts as open (literally "not Completed"). No nulls in the current data. | `stg_crm_tasks.is_open` |
| 4 | **Fallback when no task is completed:** the most recently created task counts as activity regardless of status. | `int_opportunity_task_summary` |
| 5 | **Stale pipeline rate** is amount-based (stale amount ÷ eligible amount), consistent with the other amount metrics. | `stale_pipeline_rate` |
| 6 | **Day boundaries:** stale = more than 14 days; recent = 14 days or fewer (inclusive); overdue = due date strictly before the reporting date. Days are counted between calendar dates in New York time. | intermediate models |
| 7 | **Stage tie-break:** when two stage events share a timestamp (OPP-020), the higher `stage_event_id` wins. | `int_opportunity_latest_stage` |
| 8 | **Literal activity rule:** if an opportunity has any completed task, its latest completion is used even when a newer open task exists (affects OPP-003 and OPP-011). | `int_opportunity_task_summary` |
| 9 | **Data quality:** tasks without an opportunity (T025, T026) are dropped; an owner missing from sales people (OPP-013, E404) makes the opportunity ineligible (relationship test set to `warn`); a null amount (OPP-010) is ignored in sums but included in counts. | staging, mart, tests |
| 10 | **Time zones:** the CRM exports UTC (confirmed); the client works in New York time. Timestamps become timezone-aware UTC in staging; days and the reporting date are cut on the `America/New_York` calendar; the dashboard shows times in ET. No timestamp in this dataset changes calendar day after conversion, so the metrics are unchanged. | `source_timezone` / `business_timezone` vars, [`macros/timezone.sql`](macros/timezone.sql) |
| 11 | **Platform:** only the CSVs were provided and Redshift access was not available, so the project runs on **Neon PostgreSQL** with dbt seeds. SQL is Redshift-compatible and `profiles.yml` has a `redshift` target. | `profiles.yml` |

## 5. Validation performed

Full output: [`validation/validation_run.log`](validation/validation_run.log) · summary: [`validation/VALIDATION.md`](validation/VALIDATION.md)

| Command | Result |
|---|---|
| `dbt debug` | All checks passed |
| `dbt build` | **PASS=84 WARN=1 ERROR=0** (4 seeds, 6 views, 2 tables, 73 data tests) |
| `dbt docs generate` | Catalog written |
| `mf validate-configs` | 0 errors, 0 future errors, 0 warnings in all 6 checks (including warehouse validation) |
| `mf query` (5 metrics, total and grouped) | Matches a manual calculation from the CSVs |
| `python dashboard/check_metrics.py` | 20 / 20 dashboard values match the semantic layer |

The one warning is intentional: the owner relationship test flags OPP-013 (owner `E404`).

Tests cover grain (`unique`, `not_null`, row-count match), accepted values (pipeline
category, task status, owner role, follow-up reason), referential integrity, task-count
consistency (overdue ≤ open ≤ total), and flag consistency (stale and follow-up only when
eligible; follow-up exactly when a reason applies; eligibility conditions hold).

## 6. Limitations and recommended follow-up

- **Not executed on Redshift.** Compatible by design only; run `dbt build --target redshift` on a cluster to confirm.
- **The reporting date does not time-travel the data.** A historical date still sees later stage changes and current task statuses. Accurate history needs snapshots (`dbt snapshot`) of opportunities, stage history, and tasks.
- **Ownership is current-state only.** Snapshots or an ownership history table would support "owner as of" reporting.
- **Average days in stage is per opportunity**, not amount-weighted.
- **The dashboard reads the mart directly** rather than the dbt Semantic Layer API (that requires dbt Cloud); consistency is enforced by `check_metrics.py`.
- **The time spine covers 2026 only**; extend it as data grows.
- **Recommended next steps:** dbt unit tests for the date-boundary rules; source freshness checks; CI running `dbt build`, `mf validate-configs`, and `check_metrics.py`; a read-only database role for the dashboard; and fixing the CRM data gaps listed above.

## 7. How to run

Requires Python 3.14 (verified) and a PostgreSQL database (Neon used here).

```bash
python -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example .env          # fill in NEON_* and DBT_PROFILES_DIR
source venv/bin/activate && set -a && source .env && set +a

dbt debug
dbt build                     # seeds, models, tests
mf validate-configs
mf query --metrics stale_pipeline_amount,stale_pipeline_rate --group-by opportunity__team_lead

streamlit run dashboard/app.py
python dashboard/check_metrics.py
```

Credentials are read from environment variables only; `.env` is git-ignored.

**Dashboard access:** the deployed dashboard should use a read-only login. [`scripts/create_dashboard_reader.sql`](scripts/create_dashboard_reader.sql) creates `dashboard_reader` (SELECT on the mart only); setting `DASHBOARD_READER_ROLE=dashboard_reader` makes dbt re-apply that grant on every build.

**Note:** `dbt_project.yml` sets `partial_parse: false` because dbt 1.12 partial parsing duplicates model-level metrics when the mart is re-parsed.

## Project structure

```
ae_task_dbt/
├── dbt_project.yml · profiles.yml · requirements.txt · pyproject.toml · .env.example
├── seeds/          four source CSVs + _seeds.yml
├── models/
│   ├── staging/        4 stg_ models + _stg_models.yml
│   ├── intermediate/   2 int_ models + _int_models.yml
│   ├── marts/          fct_sales_pipeline_health, semantic model + metrics, exposure
│   └── utilities/      metricflow_time_spine
├── macros/         reporting_date, timezone (to_utc, business_date), generate_schema_name
├── tests/          3 singular tests
├── dashboard/      app.py, metrics.py, check_metrics.py
├── scripts/        create_dashboard_reader.sql (read-only role for the dashboard)
├── validation/     VALIDATION.md and command logs
└── docs/           dashboard.png, dashboard.pdf, lineage_graph.jpg
```

# Validation results

Run on 2026-12-18 against Neon PostgreSQL (target `dev`), dbt Core 1.12.8,
dbt-postgres 1.11.0, MetricFlow (dbt-metricflow 0.16.0), Python 3.14.4.
Reporting date: `2026-08-20` (default of the `reporting_date` var). Time zones:
source `UTC`, business `America/New_York` (re-run after the time zone change;
all results identical to the first run on 2026-12-10).

Full command output: [`validation_run.log`](validation_run.log) (database host and
username redacted). Dashboard vs. semantic layer: [`metric_consistency_check.log`](metric_consistency_check.log).

## Commands and results

| # | Command | Result |
|---|---|---|
| 1 | `dbt debug` | All checks passed (profiles.yml, dbt_project.yml, git, connection) |
| 2 | `dbt build` | **PASS=84 WARN=1 ERROR=0** — 4 seeds, 6 views, 2 tables, 73 data tests |
| 3 | `dbt docs generate` | Catalog written to `target/catalog.json` |
| 4 | `mf validate-configs` | 0 errors, 0 future errors, 0 warnings in all 6 checks (semantics + warehouse validation of semantic models, dimensions, entities, measures, metrics) |
| 5 | `mf query` (5 metrics, total and grouped) | Results below; totals match a manual calculation from the source CSVs |

The single warning is expected and intentional:
`relationships_stg_crm_opportunities_owner_id__employee_id__ref_stg_sales_people_`
returns 1 row — OPP-013 is owned by `E404`, who does not exist in the sales
people source. The test is configured with `severity: warn` so the known
orphan is surfaced without blocking the build; the opportunity is excluded
from the eligible pipeline.

## Metric results (reporting date 2026-08-20)

| Metric | Value |
|---|---|
| Eligible active pipeline amount | 1,070,000 |
| Stale pipeline amount | 739,000 |
| Stale pipeline rate | 0.6907 (69.1%) |
| Stale opportunity count | 6 |
| Pipeline requiring follow-up amount | 849,000 |

### By team lead

| Team lead | Eligible amount | Stale amount | Stale rate | Requiring follow-up |
|---|---|---|---|---|
| Casey Nguyen | 169,000 | 59,000 | 34.9% | 169,000 |
| Jordan Smith | 443,000 | 345,000 | 77.9% | 345,000 |
| Morgan Lee | 458,000 | 335,000 | 73.1% | 335,000 |

### By current stage

| Stage | Eligible amount | Stale count |
|---|---|---|
| New | 38,000 | 0 |
| Qualified | 228,000 | 2 |
| Proposal | 535,000 | 2 |
| Negotiation | 269,000 | 2 |

### Pipeline requiring follow-up, by reason

| Follow-up reason | Amount |
|---|---|
| Stale stage; Overdue task(s) | 425,000 |
| Stale stage; Overdue task(s); No recent follow-up | 269,000 |
| No recent follow-up | 110,000 |
| Stale stage | 45,000 |
| Stale stage; No recent follow-up | – (OPP-010, no amount) |

## Reproduce

```bash
source venv/bin/activate && set -a && source .env && set +a
dbt debug
dbt build
dbt docs generate
mf validate-configs
mf query --metrics eligible_active_pipeline_amount,stale_pipeline_amount,stale_pipeline_rate,stale_opportunity_count,pipeline_requiring_follow_up_amount
mf query --metrics stale_pipeline_amount,stale_pipeline_rate --group-by opportunity__team_lead
```

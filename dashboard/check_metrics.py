"""Check that the dashboard's metrics equal the dbt semantic-layer metrics.

Runs `mf query` (MetricFlow) for every metric, overall and by team lead, and
compares each value with the dashboard's own calculation in metrics.py.
Exits with code 1 on any mismatch.

Run from the project root with the environment loaded:
    set -a && source .env && set +a
    python dashboard/check_metrics.py
"""

import math
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

from metrics import METRICS, fetch_pipeline

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MF = Path(sys.executable).parent / "mf"
TOLERANCE = 1e-9


def mf_query(group_by: str | None = None) -> pd.DataFrame:
    """Run mf query for all metrics and return the result as a DataFrame."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "result.csv"
        cmd = [str(MF), "query", "--metrics", ",".join(METRICS), "--csv", str(out)]
        if group_by:
            cmd += ["--group-by", group_by]
        subprocess.run(cmd, cwd=PROJECT_ROOT, check=True, capture_output=True, text=True)
        return pd.read_csv(out)


def same(a, b) -> bool:
    if a is None or b is None or (isinstance(a, float) and math.isnan(a)):
        return a is None and b is None
    return abs(float(a) - float(b)) <= TOLERANCE * max(1.0, abs(float(b)))


def main() -> int:
    df = fetch_pipeline()
    eligible = df[df["is_eligible"]]
    rows = []

    overall = mf_query().iloc[0]
    for metric, fn in METRICS.items():
        rows.append(("total", metric, fn(df), overall[metric]))

    by_lead = mf_query("opportunity__team_lead").set_index("opportunity__team_lead")
    for lead, group in eligible.groupby("team_lead"):
        for metric, fn in METRICS.items():
            semantic = by_lead.loc[lead, metric]
            dashboard = fn(group)
            # A lead with no stale deals has no rows for the stale metrics in mf query.
            if pd.isna(semantic) and dashboard == 0:
                semantic = 0
            rows.append((lead, metric, dashboard, semantic))

    result = pd.DataFrame(rows, columns=["scope", "metric", "dashboard", "semantic_layer"])
    result["match"] = [same(d, s) for d, s in zip(result["dashboard"], result["semantic_layer"])]
    print(result.to_string(index=False))

    mismatches = int((~result["match"]).sum())
    print(f"\n{len(result)} comparisons, {mismatches} mismatches")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())

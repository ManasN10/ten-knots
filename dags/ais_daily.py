"""Weekly AIS pipeline (Airflow 3): find days NOAA published that aren't loaded, load them, rebuild the
crossings around them, rebuild the dbt models, and fail if a published day stays missing.

NOAA adds data about once a quarter, so most weekly runs find nothing and finish in seconds. Every step is
safe to rerun: a load replaces that date's files, and a rebuild replaces those months' outputs.

The repo is mounted at /opt/tenknots in the containers (see docker-compose in docs/airflow.md).
"""

from __future__ import annotations

import datetime as dt
import os
import subprocess
from pathlib import Path

from airflow.sdk import dag, task

REPO = Path(os.environ.get("TENKNOTS_REPO", "/opt/tenknots"))
DATA = REPO / "data"
PY = os.environ.get("TENKNOTS_PYTHON", "python")


def sh(*args: str) -> None:
    subprocess.run([PY, *args], cwd=REPO, check=True)


@dag(
    dag_id="ais_daily",
    schedule="@weekly",
    start_date=dt.datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    tags=["ten-knots"],
)
def ais_daily():
    @task
    def find_missing_days() -> list[str]:
        from tenknots import schedule

        return [str(d) for d in schedule.missing_days(DATA)]

    @task(retries=3, retry_delay=dt.timedelta(minutes=10), max_active_tis_per_dagrun=2)
    def load_day(day: str) -> str:
        sh("-m", "tenknots.load", "--start", day, "--end", day)
        return day

    @task
    def build_crossings(days: list[str]) -> list[str]:
        from tenknots import schedule

        months = schedule.affected_months([dt.date.fromisoformat(d) for d in days])
        if months:
            sh("-m", "tenknots.season", "--months", ",".join(months), "--force")
        return months

    @task
    def dbt_build(months: list[str]) -> None:
        if not months:
            return
        # The season tables hold rule-on rows for every port and month. dbt summarizes them, so it may run
        # on them only after DESIGN.md carries the season amendment, committed and pushed.
        from tenknots import crossings

        crossings.design_commit(REPO)
        if "**Amendment," not in (REPO / "DESIGN.md").read_text():
            raise RuntimeError("DESIGN.md has no season amendment yet; the season tables stay unread")
        env = {
            **os.environ,
            "TENKNOTS_DATA": str(DATA),
            "TENKNOTS_CROSSINGS": str(DATA / "silver_season" / "*" / "fct_zone_crossing" / "*" / "*.parquet"),
        }
        subprocess.run(["dbt", "build", "--project-dir", "dbt", "--profiles-dir", "dbt"], cwd=REPO, check=True, env=env)

    @task(trigger_rule="all_done")
    def check_freshness() -> None:
        from tenknots import schedule

        counts = schedule.record_missing(DATA, schedule.missing_days(DATA))
        late = schedule.stale(counts)
        if late:
            raise RuntimeError(f"published by NOAA but still missing after 2 runs: {', '.join(late)}")

    days = find_missing_days()
    loaded = load_day.expand(day=days)
    months = build_crossings(loaded)
    dbt_build(months) >> check_freshness()


ais_daily()

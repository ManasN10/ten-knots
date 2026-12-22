# The weekly pipeline

`dags/ais_daily.py` is one Airflow 3 DAG, run weekly:

| Task | Does |
|---|---|
| `find_missing_days` | Lists NOAA's daily files (`tenknots.schedule.published_days`) and compares them with `data/manifest.csv` |
| `load_day` | One mapped task per missing day, at most 2 at once, 3 retries. The manifest is locked while each load updates it |
| `build_crossings` | Rebuilds the season months that hold a loaded day or the day either side of it |
| `dbt_build` | Models and tests on the season tables. Refuses until DESIGN.md carries the season amendment, committed and pushed |
| `check_freshness` | Fails if a day NOAA has published is still missing after 2 runs in a row (`data/missing_runs.json`) |

Every task is safe to rerun. A load replaces that date's files, and a rebuild replaces those months' outputs.
The decision logic lives in `tenknots/schedule.py`, tested in `tests/test_schedule.py` without Airflow.

## Status

Written and linted only: Docker isn't installed on the machine this was built on, so the DAG hasn't run yet.
The backfill test (delete three days, run the DAG, confirm the output is identical) is still to do.

## Running it

1. Install Docker Desktop.
2. Download Airflow's compose file for 3.x:
   `curl -LfO https://airflow.apache.org/docs/apache-airflow/stable/docker-compose.yaml`
3. In it, mount the repo at `/opt/tenknots` and point `dags` at `./dags`; add
   `TENKNOTS_REPO=/opt/tenknots` and install the project in the image (`pip install -e /opt/tenknots[dev]`, plus a
   Java runtime for Spark).
4. `docker compose up airflow-init && docker compose up -d`, then trigger `ais_daily` in the UI at
   http://localhost:8080.

If the DAG doesn't run cleanly after three real attempts, the plan is to drop Airflow and run the same steps
in a weekly GitHub Actions workflow, recording why in `docs/decisions/`.

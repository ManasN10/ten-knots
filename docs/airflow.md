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

Run on Airflow 3.4.1 in Docker on 2026-12-23, and passed the backfill test on the first attempt
([airflow_backfill.md](airflow_backfill.md), screenshot `img/airflow_backfill.png`, task log
`airflow_backfill_log.txt`): three loaded days (February 10 to 12, 2026) were moved aside; the weekly run found them
missing, reloaded them from NOAA (2 at a time), rebuilt February's crossings and ran dbt; positions and crossings came
out exactly as before. The next run found nothing missing and finished in seconds.

## Running it

`airflow/` holds the image and a small compose file (Postgres, API server, scheduler, DAG processor; local
executor). The project's packages live in their own virtualenv in the image, so they can't clash with Airflow's.

```
docker compose -f airflow/docker-compose.yaml up -d --build     # UI at http://localhost:8080
python -m tenknots.backfill_check --prepare                     # the backfill test: move three days aside
(unpause or trigger ais_daily)
python -m tenknots.backfill_check --compare                     # docs/airflow_backfill.md
docker compose -f airflow/docker-compose.yaml down
```

The compose file is for one laptop: its keys are fixed, local-only values, and the UI needs no sign-in.

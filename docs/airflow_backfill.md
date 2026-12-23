# Airflow backfill test

Written by `python -m tenknots.backfill_check --compare`. Three loaded days were moved aside, the
`ais_daily` DAG found them missing, reloaded them from NOAA and rebuilt their month; then the result was
compared with what was there before, row by row (as sets of values; Spark's file names differ each run).

**Result: the same as before.** Run on Airflow 3.4.1 in Docker (`airflow/`), first attempt.

| Table | Rows before | Rows after | Exactly equal | Largest relative difference |
|---|---|---|---|---|
| positions, 2026-02-10 | 872,995 | 872,995 | yes | 0.0e+00 |
| positions, 2026-02-11 | 813,984 | 813,984 | yes | 0.0e+00 |
| positions, 2026-02-12 | 902,996 | 902,996 | yes | 0.0e+00 |
| fct_zone_crossing, 2026-02 | 2,462 | 2,462 | yes | 0.0e+00 |
| speed_profile, 2026-02 | 1,083 | 1,083 | no | 1.3e-15 |
| speed_histogram, 2026-02 | 3,337 | 3,337 | no | 8.6e-16 |

Rows that are not exactly equal differ only in sums of decimals, which Spark adds in no fixed order: every
such row matched on its keys, and every sum agreed to within 1e-09 of its value.

Screenshot: `docs/img/airflow_backfill.png`. Task log: `docs/airflow_backfill_log.txt`.

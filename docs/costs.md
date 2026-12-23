# Costs

Ceiling $25, target $0. **Final: $0.** Checked 2026-12-23, at the end of the season analysis.

| Run | Where | Compute | Cost |
|---|---|---|---|
| NOAA downloads: the season, Oct 1, 2025 to May 31, 2026, the April-May 2024 extension, and padding days (332 files, 80.0 GB) | laptop, NOAA's public storage | none billed | $0 |
| Regional and national loads (DuckDB) | laptop | none billed | $0 |
| Crossing job, first window, sealed and rule-on, main and wide-gap (Spark) | laptop | none billed | $0 |
| Engine match, Spark against DuckDB (`docs/engine_match.md`) | laptop | none billed | $0 |
| DuckDB against Spark load timing, 1 to 30 days (`docs/benchmark.md`) | laptop | none billed | $0 |
| Storage benchmark, season crossings, window builds and season estimates (Spark, Python) | laptop | none billed | $0 |
| NOAA wave buoy and archived slow-zone pages | laptop, public websites | none billed | $0 |
| CI: lint, tests, made-up season, dbt (29 runs to Dec 23, about 114 minutes) | GitHub Actions | within the free monthly minutes | $0 |
| AWS (S3, Glue, budget) | not created | 0 DPU-hours | $0 |

`infra/` holds Terraform for a bucket, a Glue job (at most 10 workers, 60-minute timeout, no retries) and a
budget with alerts at $5, $15 and $25. It has been checked with `terraform validate` and never applied, so
there is no AWS bill to check against. If it is applied, every Glue run goes in this table with its
DPU-hours, checked against AWS billing.

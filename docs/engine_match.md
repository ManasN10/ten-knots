# Engine match

Written by `python -m tenknots.engine_match`.

The same `sql/crossings.sql` ran in Spark (local mode) and in DuckDB on the same 40 bronze files (CHES, 2025-10-01 to 2025-11-08, plus one day on each side). DuckDB needs three function names changed (`tenknots/duck_crossings.py` swaps them and checks each swap); the logic is the same text.

**Result: MATCH.** Same rows, and every value equal to six decimals (tolerance 5e-07).

| Table | Spark rows | DuckDB rows | Only in Spark | Only in DuckDB | Columns | Columns differing | Largest difference |
|---|---|---|---|---|---|---|---|
| fct_zone_crossing | 1,435 | 1,435 | 0 | 0 | 20 | none | 6.3e-13 |
| speed_histogram | 2,256 | 2,256 | 0 | 0 | 7 | none | 2.8e-13 |
| speed_profile | 535 | 535 | 0 | 0 | 7 | none | 4.5e-13 |

| Engine | Run time (s) | DPU-hours | Cost |
|---|---|---|---|
| Spark, laptop | 339.1 | none (laptop) | $0 |
| DuckDB, laptop | 16.2 | none (laptop) | $0 |

Run time includes starting the engine and reading the files, and Spark's includes writing its crossing table to Parquet once to read the timestamps back exactly.

# Storage benchmark

Written by `make bench` from the saved Spark event logs (`data/bench/logs/`).

**Test run on 3 days only.** It checks the scripts and the parser end to end. The 30-day run (`make bench-run`) has not been done yet, so these numbers are not the result.

**Data:** the national copy, 2026-01-01 to 2026-01-03 (3 days). Same rows in every layout, Parquet with zstd, one file per day (a day is about 80 MB, under the 128-256 MB target), 8 MB row groups so statistics can skip inside a file.

| Layout | Files are |
|---|---|
| A | by date, unsorted |
| B | by date, sorted by ship and time |
| C | by date, sorted by H3 cell |

**Runs:** layouts in random order, each run a fresh Spark process on this laptop (local mode). Median of Q1 3, Q2 3, Q3 3, Q4 3, S1 3, S2 3 runs.

| Query | Layout | Seconds | MB read | MB in files opened | Files read | Rows read | Shuffle MB | Spill MB | Longest/median task | Runs |
|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | A | 1.84 | 6 | 258 | 1 | 8,497,825 | 0 | 0 | 1.1 | 3 |
| Q1 | B | 1.91 | 4 | 87 | 1 | 8,163,145 | 0 | 0 | 1.1 | 3 |
| Q1 | C | 1.00 | 0 | 82 | 1 | 280,000 | 0 | 0 | 3.2 | 3 |
| Q2 | A | 3.39 | 17 | 745 | 3 | 24,555,549 | 0 | 0 | 1.0 | 3 |
| Q2 | B | 1.98 | 10 | 252 | 3 | 23,640,869 | 0 | 0 | 1.0 | 3 |
| Q2 | C | 1.28 | 1 | 237 | 3 | 860,000 | 0 | 0 | 4.2 | 3 |
| Q3 | A | 2.85 | 20 | 745 | 3 | 24,555,549 | 0 | 0 | 1.0 | 3 |
| Q3 | B | 0.72 | 1 | 252 | 3 | 60,000 | 0 | 0 | 2.1 | 3 |
| Q3 | C | 1.03 | 3 | 237 | 3 | 1,679,809 | 0 | 0 | 3.6 | 3 |
| Q4 | A | 28.05 | 34 | 745 | 3 | 24,555,549 | 676 | 0 | 2.6 | 3 |
| Q4 | B | 42.54 | 11 | 252 | 3 | 24,555,549 | 626 | 0 | 3.0 | 3 |
| Q4 | C | 31.12 | 10 | 237 | 3 | 24,555,549 | 626 | 0 | 2.7 | 3 |
| S1 | C | 7.42 | 0 | 237 | 3 | 24,555,549 | 197 | 0 | 2.5 | 3 |
| S2 | C | 27.21 | 1 | 237 | 3 | 49,111,098 | 197 | 0 | 1.3 | 3 |

*MB read* is what Spark actually read from disk (task input bytes); *MB in files opened* is the total size of the files the scan touched. The gap is what Parquet skipped: unused columns, and row groups whose min/max statistics ruled them out. That skipping is what sorting buys.

![Benchmark](img/benchmark.png)

## What it says

Layout C wins overall: its run time is 0.54 times layout A's on average across Q1 to Q4 (geometric mean). Q3 (one ship, all days) is where it loses most: 1.03 s against 0.72 s for layout B, and it is slower than the unsorted layout A on Q4. If most queries asked for one ship rather than one place, layout B would be the better choice; if both matter, keep one copy in each order.

## Skew

Ships can't cause skew: one position a minute caps a ship at 43,200 rows in 30 days. Places can.

| H3 cell (res 5) | Center (lat, lon) | Positions |
|---|---|---|
| 85446c0ffffffff | 29.81, -95.05 | 471,628 |
| 8544a13bfffffff | 26.16, -80.16 | 422,125 |
| 8529a413fffffff | 32.66, -117.23 | 326,175 |
| 8529a563fffffff | 33.78, -118.26 | 318,523 |
| 8528d543fffffff | 47.65, -122.25 | 289,387 |
| 8528d557fffffff | 47.57, -122.44 | 285,640 |
| 8528d547fffffff | 47.70, -122.45 | 275,577 |
| 852a1073fffffff | 40.72, -74.09 | 269,384 |
| 8544a113fffffff | 25.75, -80.14 | 247,487 |
| 85444657fffffff | 29.96, -90.19 | 236,218 |

A window function per cell on layout C, after two ways of spreading cells over 64 tasks:

| Repartition | Seconds | Longest/median task |
|---|---|---|
| by cell (hash) | 7.42 | 2.5 |
| by cell range | 27.21 | 1.3 |

Spark's adaptive skew handling splits skewed partitions in joins only. It does nothing for a window function partitioned by cell, so one busy cell still lands in one task.

## DuckDB against Spark

Regional load (read daily CSV, keep the East Coast, write Parquet), same machine, same input files.

| Days | DuckDB seconds | Spark seconds | Faster |
|---|---|---|---|
| 1 | 1.1 | 11.4 | DuckDB |
| 5 | 5.2 | 13.9 | DuckDB |
| 30 | 30.7 | 56.7 | DuckDB |

Spark never wins here: DuckDB is faster at every size up to 30 days on one laptop (Spark's start-up time not counted). Spark was used for the crossing job because the same SQL then runs unchanged on a cluster when the data outgrows one machine; on one machine at this size it is not needed.

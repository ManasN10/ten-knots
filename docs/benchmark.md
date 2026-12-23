# Storage benchmark

Written by `make bench` from the saved Spark event logs (`data/bench/logs/`).


**4 runs redone.** The laptop slept during them, so Spark's wall-clock timings included the sleep. They were set aside (`data/bench/slept/`) and run again after the others, so those repetitions are out of their random order: Q2_C_0, Q4_A_2, Q4_C_0, S1_C_1.

**Data:** the national copy, 2026-01-01 to 2026-01-30 (30 days). Same rows in every layout, Parquet with zstd, one file per day (a day is about 80 MB, under the 128-256 MB target), 8 MB row groups so statistics can skip inside a file.

| Layout | Files are |
|---|---|
| A | by date, unsorted |
| B | by date, sorted by ship and time |
| C | by date, sorted by H3 cell |

**Runs:** layouts in random order, each run a fresh Spark process on this laptop (local mode). Median of Q1 5, Q2 5, Q3 5, Q4 3, S1 3, S2 3 runs.

| Query | Layout | Seconds | MB read | MB in files opened | Files read | Rows read | Shuffle MB | Spill MB | Longest/median task | Runs |
|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | A | 1.46 | 6 | 258 | 1 | 8,497,825 | 0 | 0 | 1.1 | 5 |
| Q1 | B | 1.20 | 4 | 87 | 1 | 8,163,145 | 0 | 0 | 1.1 | 5 |
| Q1 | C | 0.59 | 0 | 82 | 1 | 280,000 | 0 | 0 | 2.7 | 5 |
| Q2 | A | 8.86 | 166 | 7464 | 30 | 245,372,571 | 0 | 0 | 1.8 | 5 |
| Q2 | B | 8.87 | 90 | 2548 | 30 | 236,010,961 | 0 | 0 | 1.5 | 5 |
| Q2 | C | 1.72 | 11 | 2392 | 30 | 8,594,880 | 0 | 0 | 3.7 | 5 |
| Q3 | A | 10.34 | 200 | 7464 | 30 | 245,361,814 | 0 | 0 | 1.6 | 5 |
| Q3 | B | 0.70 | 7 | 2548 | 30 | 600,000 | 0 | 0 | 5.0 | 5 |
| Q3 | C | 3.42 | 25 | 2392 | 30 | 19,507,401 | 0 | 0 | 1.7 | 5 |
| Q4 | A | 295.55 | 332 | 7464 | 30 | 245,372,571 | 6524 | 123712 | 1.5 | 3 |
| Q4 | B | 323.83 | 103 | 2548 | 30 | 245,312,571 | 6265 | 128693 | 1.5 | 3 |
| Q4 | C | 290.00 | 99 | 2392 | 30 | 245,372,571 | 6265 | 122803 | 1.5 | 3 |
| S1 | C | 76.05 | 1 | 2392 | 30 | 245,372,571 | 1971 | 13396 | 3.4 | 3 |
| S2 | C | 190.55 | 2 | 2392 | 30 | 490,745,142 | 1970 | 17462 | 1.1 | 3 |

*MB read* is what Spark actually read from disk (task input bytes); *MB in files opened* is the total size of the files the scan touched. The gap is what Parquet skipped: unused columns, and row groups whose min/max statistics ruled them out. That skipping is what sorting buys.

![Benchmark](img/benchmark.png)

## What it says

Layout C wins overall: its run time is 0.40 times layout A's on average across Q1 to Q4 (geometric mean). Q3 (one ship, all days) is where it loses most: 3.42 s against 0.70 s for layout B. If most queries asked for one ship rather than one place, layout B would be the better choice; if both matter, keep one copy in each order.

## Skew

Ships can't cause skew: one position a minute caps a ship at 43,200 rows in 30 days. Places can.

| H3 cell (res 5) | Center (lat, lon) | Positions |
|---|---|---|
| 8544a13bfffffff | 26.16, -80.16 | 4,866,332 |
| 85446c0ffffffff | 29.81, -95.05 | 4,662,522 |
| 8529a413fffffff | 32.66, -117.23 | 3,475,305 |
| 8529a563fffffff | 33.78, -118.26 | 3,270,807 |
| 8528d557fffffff | 47.57, -122.44 | 2,814,450 |
| 8528d543fffffff | 47.65, -122.25 | 2,775,123 |
| 8544ae8ffffffff | 26.74, -80.00 | 2,768,611 |
| 852a1073fffffff | 40.72, -74.09 | 2,668,242 |
| 8528d547fffffff | 47.70, -122.45 | 2,645,247 |
| 8544a113fffffff | 25.75, -80.14 | 2,458,418 |

A window function per cell on layout C, after two ways of spreading cells over 64 tasks:

| Repartition | Seconds | Longest/median task |
|---|---|---|
| by cell (hash) | 76.05 | 3.4 |
| by cell range | 190.55 | 1.1 |

Spark's adaptive skew handling splits skewed partitions in joins only. It does nothing for a window function partitioned by cell, so one busy cell still lands in one task.

## DuckDB against Spark

Regional load (read daily CSV, keep the East Coast, write Parquet), same machine, same input files.

| Days | DuckDB seconds | Spark seconds | Faster |
|---|---|---|---|
| 1 | 1.1 | 11.4 | DuckDB |
| 5 | 5.2 | 13.9 | DuckDB |
| 30 | 30.7 | 56.7 | DuckDB |

Spark never wins here: DuckDB is faster at every size up to 30 days on one laptop (Spark's start-up time not counted). Spark was used for the crossing job because the same SQL then runs unchanged on a cluster when the data outgrows one machine; on one machine at this size it is not needed.

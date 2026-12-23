# Ten Knots

How much time does the seasonal 10-knot speed rule for right whales add to a cargo ship's trip into the
Chesapeake Bay? A pipeline over NOAA's public ship-position data, with the analysis plan committed before
any rule-on number was computed.

## The question and the answer

At the Chesapeake Bay entrance, the seasonal 10-knot rule added about **21.4 minutes per 20 nautical miles** to cargo ships' trips (95% interval 14.8 to 28.1), measured as the rule switched off on May 1, 2026. A 2020 government study of 2017 data implies about 33.

The same switch-off a year earlier, in spring 2024, gives 7.5 (−6.6 to 21.6), but that estimate is weak. Voluntary slow zones off the Chesapeake took out 26 of its 61 days (April 1 to April 10 and April 28 to May 13), including the days on either side of the switch, leaving 35. With so few days, it would reliably notice an effect (8 times out of 10) only if the effect were 29.4 minutes or more; spring 2026 can notice one as small as 15.4. Pooling spring 2024 with spring 2026 gives 19.4 (13.4 to 25.3).

## The season result

The plan was amended before April was opened ([DESIGN.md](DESIGN.md), commit `6bcb986`) to add the switch-off on May 1, 2026. One rule in it, leaving out ships under 5 knots outside the zone (waiting offshore), was chosen after the November result was seen, so the unseen April-May window carries the main result.

- **Smallest detectable effect, April-May 2026:** 15.4 minutes per 20 nm, found 80% of the time ([season gate](docs/season_gate.md), from rule-off days only). DESIGN.md's limits: 12 or less, continue; 12 to 20, continue and also add April and May 2024; above 20, description only. 15.4 falls under the 12-to-20 limit, so: **continue, and add April and May 2024**.
- **Days around May 1, 2026 left out: 0** of 61 (0 slow-zone days, 0 days with under 3 crossings). What is left out near the switch is crossings, not days: 21 within 6 hours of it. With 2 cut short by the edge of the data and 44 under 5 knots outside, that leaves 1,244 of 1,311 cargo crossings.

Fall 2025 is the switch-on, October 1 to November 8, 2025; spring is April and May, around the switch-off on May 1. Fall 2025 appears twice: "as first published" (below, under the first window) is the original estimate, made before this season's analysis, and "with the season's rules" is the same switch-on measured again after leaving out ships crawling or waiting offshore and trips cut short by the edge of the data, as every other season result does.

| Estimate | Extra minutes per 20 nm (95% interval) |
|---|---|
| Spring 2026, Chesapeake (main result) | 21.4 (14.8 to 28.1) |
| Spring 2026, without the 5-knot rule | 24.8 (14.8 to 34.7) |
| Fall 2025 and spring 2026, pooled | 19.8 (13.5 to 26.0) |
| Fall 2025, with the season's rules | 16.4 (2.9 to 29.8) |
| Spring 2024 alone (extension) | 7.5 (−6.6 to 21.6) |
| Spring 2024 and spring 2026, pooled (extension) | 19.4 (13.4 to 25.3) |
| New York, spring 2026 | 13.2 (5.4 to 21.1); 12.9 (5.3 to 20.6) without its one position jump |
| Delaware Bay, spring 2026 | 26.0 (15.3 to 36.7) |
| Morehead City, spring 2026 | not estimable |

- **The two switches** are single events shared by every port: anything else that changed on November 1 or May 1 would look the same.
- **The 5-knot rule** didn't change who was left out at the switch. Share under 5 knots outside: 3.2% with the rule off, 3.1% with it on; adjusted for the same things as the estimate, the change is 0.4 (−2.7 to 3.5) percentage points.
- **Fake switches** in winter, when the rule never changes: 38 of them ranged from −5.7 to 8.4; 0% were as large as the real one.
- **Speeds:** 8% of inside-zone cargo miles were above 10 knots in April, 58% in May; the inside band averaged 8.5 and 9.9 knots.

Every season estimate, in plain words: [docs/results.md](docs/results.md). Crossings in the season data hold a position jump (over 60 knots in a band) and are flagged, not dropped; one is in New York's estimate, published as is, with the estimate without it beside it.

![Season results](docs/img/season_all_results.png)

![Speed spread, April against May](docs/img/season_speed_spread.png)

## The first window (switch-on, November 2025)

Published before the season amendment, and left as it was:

After the rule switched on, cargo ships at the Chesapeake entrance took **19.6 more minutes per 20 nautical miles** inside the zone, relative to the water just outside it, than in October, after adjusting for direction, ship length, a seasonal slope and day of week (95% interval 0.4 to 38.7). This is a before-and-after description, not a causal estimate: days are so noisy that October alone would catch an effect only if it were about 41 minutes or more (80% of the time), so the plan committed in advance calls for description.

## Three measured numbers

| | |
|---|---|
| Ship positions read | 329,426,658 (39 daily files, 2025-10-01 to 2025-11-08) |
| Complete zone crossings | 1,435, of which 786 cargo |
| Change in the inside-minus-outside gap | 19.6 minutes per 20 miles (0.4 to 38.7) |

![Speed spread](docs/img/speed_spread.png)

Inside the zone, 58% of cargo miles were sailed above 10 knots before November 1 and 10% from November 1 to 8.

![Speed by distance](docs/img/speed_distance.png)

Pooling all cargo miles, ships averaged 9.9 knots in the inside band before the switch and 8.4 after (the typical single crossing was a little faster: median 10.4 and 9.1). The outside band, past the 20-mile zone edge, is the comparison.

## How it works

```mermaid
flowchart LR
  A[NOAA daily files<br/>about 8M positions each] -->|DuckDB| B[Regional Parquet]
  B -->|Spark SQL| C[Zone crossings]
  C --> D[Daily gap series]
  D -->|regression + simulated cutoff| E[Effects and charts]
```

1. `tenknots/load.py` downloads each day, checks size and hash, and keeps the East Coast as Parquet (UTC).
2. `sql/crossings.sql` turns positions into crossings of each zone, one per ship per stay in the corridor.
3. Each crossing gets minutes per 20 miles inside (5 to 18 miles out) and outside (22 to 35 miles).
4. `tenknots/inference.py` averages the inside-minus-outside gap by day and regresses it on the rule,
   a seasonal slope and day of week, with Newey-West errors and a cutoff set by simulation.
5. Rule-on data stays sealed in code until `DESIGN.md` is committed and pushed.

## How sure this is

- **One port, one switch.** 786 cargo crossings, but only one switch-on event. Anything else that changed on November 1 could be mistaken for the rule.
- **Noisy days.** October alone could detect an effect of 41.4 minutes 80% of the time ([gate 2](docs/gate2.md)). A small share of ships move very slowly outside the zone, as if waiting, and they swing daily averages.
- **Only 8 rule-on days** (November 1 to 8) before a voluntary slow zone was announced off Virginia Beach.
- **Speeds before and after.** Median cargo speed inside the zone went from 10.4 to 9.1 knots; outside, from 11.0 to 10.6. In knots, the model gives −1.67 (−2.92 to −0.43).
- **Checks that could have warned of trouble.** Tugs, whose speeds barely moved in the 2017 study, changed by −0.14 knots (−1.20 to 0.92). Using the inside band alone gives 19.9 minutes, close to the main result, so ships do not seem to make up time outside. Dropping the seasonal slope moves the estimate to 27.5: the daily gap was already drifting up in late October.
- **Data checks passed** ([gate 1](docs/gate1.md)): 39 of 39 files, 20.9 cargo crossings a day, 97% of crossings reach both bands. Zone lines were checked against NOAA's shapes ([zones](docs/zones.md)).

Every secondary result named in `DESIGN.md`, whatever it shows:

| Result | Ships | Estimate | Interval | Unit | Days | Note |
|---|---|---|---|---|---|---|
| knots | cargo | −1.7 | −2.9 to −0.4 | knots (slower is negative) | 39 |  |
| log minutes | cargo | 16.5 | 3.8 to 30.9 | percent | 39 |  |
| no seasonal slope | cargo | 27.5 | 13.2 to 41.8 | minutes per 20 nm | 39 |  |
| inside only | cargo | 19.9 | 6.5 to 33.3 | minutes per 20 nm | 39 | Outside column set to a constant |
| tankers | tanker | not estimable | | minutes per 20 nm | 3 | Not estimable: only 3 days had 3 or more crossings, 0 of them with the rule on |
| tugs knots | tug | −0.1 | −1.2 to 0.9 | knots (slower is negative) | 21 |  |
| window ends nov 6 | cargo | 18.3 | −5.7 to 42.3 | minutes per 20 nm | 37 | Slow zone east of Virginia Beach took effect Nov 7 |
| window starts oct 12 | cargo | 23.8 | −5.4 to 53.1 | minutes per 20 nm | 28 | October 1 to 11 not confirmed free of slow zones |
| wide gap | cargo | 22.1 | −0.5 to 44.7 | minutes per 20 nm | 39 | Inside 5-15, outside 25-35, at least 6 miles each |
| no government codes | cargo | 19.6 | 0.4 to 38.7 | minutes per 20 nm | 39 | 85 ships reported code 35 or 55 nearby; 0 of them made cargo crossings and were dropped |
| wave height | cargo | 18.2 | −0.9 to 37.2 | minutes per 20 nm | 39 | Daily mean wave height at buoy 44099 added |

![All results](docs/img/all_results.png)

## The engineering

The whole season is loaded: 243 daily files (2025-10-01 to 2026-05-31, 57.6 GB compressed), 1,993,062,790 positions read and 269,048,248 kept for the East Coast. The 2024 extension adds 61 days (534,778,674 positions), and 28 more days were loaded only to finish crossings at a window's edge: 2,764,555,412 positions and 80.0 GB in all.

**Two engines, one answer.** The same `sql/crossings.sql` run in Spark and in DuckDB on the first window gives the same 1,435 crossings, every column within 5e-07 (`docs/engine_match.md`). DuckDB took 16 seconds and Spark 339 on this laptop.

**Loading NOAA's files** (compressed CSV to Parquet, same rows kept by both):

| Days | DuckDB, seconds | Spark, seconds |
|---|---|---|
| 1 | 1.1 | 11.4 |
| 5 | 5.2 | 13.9 |
| 30 | 30.7 | 56.7 |

DuckDB is faster at every size here. Spark is used for the crossing job because the same SQL runs unchanged on a cluster (`infra/`) when the data outgrows one machine.

**Storage layout** (`docs/benchmark.md`): 30 days of national positions, the same rows stored three ways, median seconds in local Spark:

| Query | A: unsorted | B: by ship, time | C: by H3 cell |
|---|---|---|---|
| Q1: one corridor, one day | 1.46 | 1.20 | 0.59 |
| Q2: one corridor, all 30 days | 8.86 | 8.87 | 1.72 |
| Q3: one ship, all 30 days | 10.34 | 0.70 | 3.42 |
| Q4: the full crossing job, four ports | 295.55 | 323.83 | 290.00 |

Sorting by place makes the corridor queries fastest, but the one-ship query is 5 times faster sorted by ship: no single order wins every query. The full crossing job reads everything, so layout barely changes it.

## Run it yourself

Needs Python 3.12 or 3.13 and Java 17 or 21. The sample is a made-up season, so nothing is downloaded.

```sh
make setup
make test
make sample
```

## What went wrong

- **Laptop time zone.** Every time shifted by 5 hours with no error when naive timestamps went into Spark. Caught now by `test_00`, `test_11`.
- **Two positions in one minute.** Division by zero stopped the job. Caught now by `test_03`.
- **Ships that anchor between the bands.** They vanished from the results. Caught now by `test_04`.

More in [docs/incidents.md](docs/incidents.md).

## Sources

- Ship positions: NOAA Office for Coastal Management, AIS daily files, https://www.fisheries.noaa.gov/inport/item/77594
- The rule: 50 CFR 224.105. Zone shapes: NOAA Fisheries, https://www.fisheries.noaa.gov/inport/item/70994
- Voluntary slow zones: NOAA Fisheries bulletins, listed in `data_ref/slow_zones.csv`
- Waves: NDBC buoy 44099, https://www.ndbc.noaa.gov/station_page.php?station=44099
- Industrial Economics et al. (2020), economic analysis of the vessel speed rule, 2017 data: https://tethys.pnl.gov/sites/default/files/publications/Industrial_economics_et_al_2020.pdf
- NOAA Fisheries' own North Atlantic Right Whale Speed Zone Dashboard, which reports speeds in the zones: https://www.fisheries.noaa.gov/endangered-species-conservation/north-atlantic-right-whale-speed-zone-dashboard

## Where each number comes from

Season estimates: `docs/results/season_effects.json` (every estimate, both analyses: `docs/results/effects_all.csv`); season charts: `docs/results/season_charts.json`; season gate: `docs/season_gate.json`. Positions and crossings: `docs/results/summary.json`. Estimates and before-and-after numbers: `docs/results/effects.json`. Chart numbers: `docs/results/charts.json`. Gates: `docs/gate1.json`, `docs/gate2.json`. Season files: the load manifest, copied into `summary.json`. Engines and storage: `docs/engine_match.json`, `docs/results/engines.csv`, `docs/results/benchmark_results.csv`. All are written by the code; `make readme` rebuilds this file from them.

Design committed before any rule-on result: `b7a48a6`.

# Gate 2: October, Chesapeake cargo

Written by `python -m tenknots.gate2`. October rule-off rows only. DESIGN.md was committed first.

| Number | Value |
|---|---|
| Smallest detectable effect (80% of the time) | 41.4 minutes per 20 miles |
| Cutoff for a true 5% false-positive rate | 3.04 (the usual value is 1.96) |
| Real day-to-day swing (sd) | 11.9 minutes |
| Crossing noise in a daily average (sd) | 14.3 minutes |
| Day-to-day carry-over used in the simulation | 0.50 |
| October cargo crossings used | 653 on 31 days |

**Decision rule from DESIGN.md:** Report before and after as a description only, with no causal wording.

## Where the noise comes from

Minutes per 20 miles across October cargo crossings, at the 5th, 25th, 50th, 75th and 95th percentiles:

| | 5% | 25% | 50% | 75% | 95% |
|---|---|---|---|---|---|
| Inside | 74 | 93 | 116 | 138 | 190 |
| Outside | 70 | 89 | 109 | 134 | 283 |
| Gap | -146 | -7 | 2 | 15 | 54 |

The gap has a standard deviation of 72 minutes per crossing, mostly from the slow
tail outside: 6.6% of crossings average under 5 knots in the outside band, against 0.6% inside. These look like ships waiting offshore at low speed. The design averages minutes, so a few of them move a whole day.

## Fake switches

For each start day from October 9 to 24, October rows were relabeled as if the rule ran for 8 days,
and the full estimate was run. The windows overlap heavily, so this is a check for obvious trouble,
not a test.

Estimates ranged from -6.2 to 4.9 minutes (mean -0.5). 0 of 16 intervals left out zero.

![Fake switches](img/fake_switches.png)

## Rerun

| Table | Rows | Identical |
|---|---|---|
| fct_zone_crossing | 1167 | yes |
| speed_histogram | 1346 | yes |
| speed_profile | 270 | yes |

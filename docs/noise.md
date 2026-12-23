# Why the smallest detectable effect was 41.4 minutes

Written by `python -m tenknots.noise`. October rule-off rows only (Chesapeake cargo, 653 crossings on 31 days): the same rows and calculation as gate 2, with one input changed at a time. No rule-on row is read.

## Where the 41.4 comes from

| If only this were left | Smallest detectable effect |
|---|---|
| Everything (as published) | 41.4 |
| Crossing noise only (no real day-to-day swing) | 25.2 |
| Day-to-day swing only (no crossing noise) | 32.7 |
| Everything, but no seasonal slope in the design | 30.7 |

- **Days with few crossings are not the problem.** Every October day had at least 13 cargo crossings (median 20).
- **The plan's carry-over is cautious.** Neighbouring days were assumed to be at least 0.5 alike; October measured -0.39. This is kept: the floor is in DESIGN.md.
- **The slope costs about 11 minutes.** It stays: DESIGN.md chose it because without it, seasonal drift looks like a rule effect.

## Slow ships drive both kinds of noise

44 crossings (6.8%) averaged under 5 knots in a band, and they carry 83% of the squared gap. The 3 crawls under 2 knots alone carry 30%. The three most extreme days each come down to one of them:

| Day | Crossings | Day's gap vs October | Without its slowest crossing | That crossing, outside |
|---|---|---|---|---|
| 2025-10-19 | 20 | -56 | -35 | 2.0 knots |
| 2025-10-27 | 23 | -54 | -23 | 1.5 knots |
| 2025-10-01 | 15 | -32 | -15 | 3.2 knots |

Without those three days the smallest detectable effect is 20.7, and the real day-to-day swing left over is 0.0: the "weather" in October's day-to-day swing was mostly a few slow ships.

## Fixes, measured the same way

| Fix | Crossings kept | Smallest detectable | Cutoff | Day swing sd | Crossing noise sd |
|---|---|---|---|---|---|
| Leave out crawls, under 2 knots in either band (already decided for the season) | 650 | 27.8 | 2.87 | 6.2 | 12.4 |
| Leave out crossings under 5 knots in the outside band | 609 | 16.0 | 3.14 | 3.2 | 6.6 |
| Leave out crossings under 5 knots in either band | 608 | 17.5 | 3.28 | 3.8 | 6.6 |
| Cap each crossing's gap at October's 5th and 95th percentiles (-146 to 54) | 653 | 22.0 | 2.94 | 5.6 | 8.9 |

Leaving out slow crossings outside, at other thresholds:

| Outside under | Left out | Smallest detectable |
|---|---|---|
| 3 knots | 10 | 23.8 |
| 4 knots | 29 | 16.4 |
| 5 knots | 44 | 16.0 |
| 6 knots | 66 | 10.7 |
| 7 knots | 89 | 11.6 |

# Season results in plain words

Written by `python -m tenknots.results_md` from `data/gold/season_effects.json` (copied to `docs/results/season_effects.csv`). All numbers are extra minutes per 20 nautical miles inside the zone, relative to just outside it, with the rule on, with 95% intervals, unless a row says otherwise. Design: `DESIGN.md` and its amendment (`6bcb986`).

## The answer

**Main result (April-May 2026, Chesapeake cargo): 21.4 (14.8 to 28.1).** The rule switched off on May 1. The smallest effect this window could reliably detect was 15.4 minutes.

## Do the two switches agree?

- Switch-off, April-May 2026: 21.4 (14.8 to 28.1)
- Switch-on, October-November 2025, under the same new rules: 16.4 (2.9 to 29.8)
- Switch-on, as published before the amendment: 19.6 (0.4 to 38.7)

**They agree:** the intervals overlap. Pooled, the two windows give 19.8 (13.5 to 26.0).

## Every season estimate

| Result | Window | Port | Group | 5-knot rule | Estimate (95% interval) | Unit | Crossings | Note |
|---|---|---|---|---|---|---|---|---|
| estimate | April-May 2026 | CHES | cargo | yes | 21.4 (14.8 to 28.1) | minutes per 20 nm | 1244 |  |
| estimate | both 2025-26 windows pooled | CHES | cargo | yes | 19.8 (13.5 to 26.0) | minutes per 20 nm | 1968 |  |
| window starts oct 12 | both 2025-26 windows pooled | CHES | cargo | yes | 20.1 (14.1 to 26.1) | minutes per 20 nm | 1754 | October 1 to 11 not confirmed free of slow zones |
| estimate | October-November 2025 | CHES | cargo | yes | 16.4 (2.9 to 29.8) | minutes per 20 nm | 724 |  |
| window starts oct 12 | October-November 2025 | CHES | cargo | yes | 15.2 (0.4 to 30.1) | minutes per 20 nm | 510 | October 1 to 11 not confirmed free of slow zones |
| estimate | April-May 2024 | CHES | cargo | yes | 7.5 (−6.6 to 21.6) | minutes per 20 nm | 637 |  |
| estimate | April-May 2024 and 2026 pooled | CHES | cargo | yes | 19.4 (13.4 to 25.3) | minutes per 20 nm | 1881 |  |
| other port | April-May 2026 | NYNJ | cargo | yes | 13.2 (5.4 to 21.1) | minutes per 20 nm | 937 | 13 slow-zone days left out |
| other port no position jumps | April-May 2026 | NYNJ | cargo | yes | 12.9 (5.3 to 20.6) | minutes per 20 nm | 936 | check, not in the design: 1 crossing(s) over 60 knots in a band (a position jump) left out |
| other port | April-May 2026 | DELB | cargo | yes | 26.0 (15.3 to 36.7) | minutes per 20 nm | 489 | 63 slow-zone days left out |
| other port | April-May 2026 | MORE | cargo | yes | not estimable | minutes per 20 nm | 56 | Not estimable: only 3 days had 3 or more crossings, 0 of them with the rule on; 0 slow-zone days left out |
| estimate | April-May 2026 | CHES | cargo | no | 24.8 (14.8 to 34.7) | minutes per 20 nm | 1285 |  |
| estimate | both 2025-26 windows pooled | CHES | cargo | no | 19.5 (9.2 to 29.8) | minutes per 20 nm | 2055 |  |
| window starts oct 12 | both 2025-26 windows pooled | CHES | cargo | no | 21.0 (11.2 to 30.8) | minutes per 20 nm | 1820 | October 1 to 11 not confirmed free of slow zones |
| estimate | October-November 2025 | CHES | cargo | no | 11.9 (−1.9 to 25.7) | minutes per 20 nm | 770 |  |
| window starts oct 12 | October-November 2025 | CHES | cargo | no | 12.9 (−3.6 to 29.4) | minutes per 20 nm | 535 | October 1 to 11 not confirmed free of slow zones |
| estimate | April-May 2024 | CHES | cargo | no | 30.4 (−5.0 to 65.8) | minutes per 20 nm | 661 |  |
| estimate | April-May 2024 and 2026 pooled | CHES | cargo | no | 26.2 (16.8 to 35.5) | minutes per 20 nm | 1946 |  |
| other port | April-May 2026 | NYNJ | cargo | no | 10.9 (3.1 to 18.8) | minutes per 20 nm | 942 | 13 slow-zone days left out |
| other port | April-May 2026 | DELB | cargo | no | 24.1 (11.6 to 36.7) | minutes per 20 nm | 493 | 63 slow-zone days left out |
| other port | April-May 2026 | MORE | cargo | no | not estimable | minutes per 20 nm | 57 | Not estimable: only 3 days had 3 or more crossings, 0 of them with the rule on; 0 slow-zone days left out |
| knots | April-May 2026 | CHES | cargo | yes | −1.6 (−2.1 to −1.2) | knots (slower is negative) | 1244 |  |
| log minutes | April-May 2026 | CHES | cargo | yes | 18.4 (13.1 to 23.8) | percent | 1244 |  |
| no seasonal slope | April-May 2026 | CHES | cargo | yes | 20.3 (16.8 to 23.8) | minutes per 20 nm | 1244 |  |
| inside only | April-May 2026 | CHES | cargo | yes | 26.5 (19.6 to 33.3) | minutes per 20 nm | 1244 | Outside column set to a constant |
| tankers | April-May 2026 | CHES | tanker | yes | 9.8 (−174.0 to 193.6) | minutes per 20 nm | 78 |  |
| tugs knots | April-May 2026 | CHES | tug | yes | −0.3 (−1.1 to 0.5) | knots (slower is negative) | 180 |  |
| no government codes | April-May 2026 | CHES | cargo | yes | 21.4 (14.8 to 28.1) | minutes per 20 nm | 1244 | 115 ships reported code 35 or 55 nearby |
| wave height | April-May 2026 | CHES | cargo | yes | 22.1 (14.9 to 29.3) | minutes per 20 nm | 1244 | Daily mean wave height at buoy 44099 added |
| wide gap | April-May 2026 | CHES | cargo | yes | 22.3 (14.1 to 30.4) | minutes per 20 nm | 1240 | Inside 5-15, outside 25-35, at least 6 miles each |
| container ships | April-May 2026 | CHES | cargo | yes | 27.1 (17.4 to 36.7) | minutes per 20 nm | 530 | Container ships inferred from where they dock (docs/containers.md) |
| container ships knots | April-May 2026 | CHES | cargo | yes | −2.1 (−2.9 to −1.3) | knots (slower is negative) | 530 | Container ships inferred from where they dock (docs/containers.md) |
| knots | October-November 2025 | CHES | cargo | yes | −1.6 (−2.9 to −0.3) | knots (slower is negative) | 724 |  |
| log minutes | October-November 2025 | CHES | cargo | yes | 15.4 (2.6 to 29.9) | percent | 724 |  |
| no seasonal slope | October-November 2025 | CHES | cargo | yes | 22.5 (9.2 to 35.9) | minutes per 20 nm | 724 |  |
| inside only | October-November 2025 | CHES | cargo | yes | 16.5 (4.3 to 28.7) | minutes per 20 nm | 724 | Outside column set to a constant |
| tankers | October-November 2025 | CHES | tanker | yes | not estimable | minutes per 20 nm | 38 | Not estimable: only 3 days had 3 or more crossings, 0 of them with the rule on |
| tugs knots | October-November 2025 | CHES | tug | yes | −0.6 (−1.6 to 0.3) | knots (slower is negative) | 86 |  |
| no government codes | October-November 2025 | CHES | cargo | yes | 16.4 (2.9 to 29.8) | minutes per 20 nm | 724 | 85 ships reported code 35 or 55 nearby |
| wave height | October-November 2025 | CHES | cargo | yes | 14.8 (−0.1 to 29.7) | minutes per 20 nm | 724 | Daily mean wave height at buoy 44099 added |
| wide gap | October-November 2025 | CHES | cargo | yes | 17.1 (−0.1 to 34.3) | minutes per 20 nm | 721 | Inside 5-15, outside 25-35, at least 6 miles each |
| container ships | October-November 2025 | CHES | cargo | yes | 21.4 (3.7 to 39.1) | minutes per 20 nm | 294 | Container ships inferred from where they dock (docs/containers.md) |
| container ships knots | October-November 2025 | CHES | cargo | yes | −2.3 (−4.2 to −0.5) | knots (slower is negative) | 294 | Container ships inferred from where they dock (docs/containers.md) |
| switch check under 5 knots outside | April-May 2026 | CHES | cargo | no | 0.4 (−2.7 to 3.5) | percentage points | 1285 | Share under 5 knots outside: 3.2% with the rule off, 3.1% with it on |
| switch check under 5 knots outside | October-November 2025 | CHES | cargo | no | 3.1 (−0.9 to 7.0) | percentage points | 770 | Share under 5 knots outside: 6.2% with the rule off, 4.8% with it on |

## Checks

- **The 5-knot rule.** Leaving out ships under 5 knots outside was chosen after the November result was seen. Without it, the main result is 24.8 (14.8 to 34.7). The share of such ships changed by 0.4 (−2.7 to 3.5) percentage points at the switch: share under 5 knots outside: 3.2% with the rule off, 3.1% with it on.
- **Fake switches.** 38 fake switches with the main window's shape, placed in winter when the rule never changes, ranged from −5.7 to 8.4 (sd 3.8). 0% were as large as the real one, and 8% of their intervals left out zero.
- **Whole season, rule on against off (description only, misleading on purpose).** Daily gap 28.4 on 181 rule-on days against 6.3 on 62 rule-off days: a difference of 22.1. This mixes winter weather and traffic with the rule, which is why the estimates compare days just before and after each switch instead.
- **April-May 2024** keeps only 35 days: spring 2024 slow zones at the Chesapeake removed April 1 to 10 and April 28 to May 13, so it says little alone (7.5 (−6.6 to 21.6)). Pooled with 2026 it gives 19.4 (13.4 to 25.3).
- **A position jump** in New York's window (a crossing over 60 knots in one band, which dbt's range test catches) moves New York from 13.2 (5.4 to 21.1) to 12.9 (5.3 to 20.6) when left out.
- **Container ships** (labelled from terminal stays; 24 of 30 confirmed by name, so exploratory): 27.1 (17.4 to 36.7) minutes, −2.1 (−2.9 to −1.3) knots. The 2017 study reported container ships slowing from 13.1 to 9.0 knots.
- **Share of miles under 10 knots** inside the zone, Chesapeake cargo, whole season: 92% with the rule on and 42% with it off. NOAA reported 78% under 10 knots for the Chesapeake in 2018-2019.

## What disagrees, or is weak

- estimate, April-May 2024, CHES, cargo, 5-knot rule: 7.5 (−6.6 to 21.6), an interval that includes zero
- estimate, October-November 2025, CHES, cargo, no 5-knot rule: 11.9 (−1.9 to 25.7), an interval that includes zero
- window starts oct 12, October-November 2025, CHES, cargo, no 5-knot rule: 12.9 (−3.6 to 29.4), an interval that includes zero
- estimate, April-May 2024, CHES, cargo, no 5-knot rule: 30.4 (−5.0 to 65.8), an interval that includes zero
- tankers, April-May 2026, CHES, tanker, 5-knot rule: 9.8 (−174.0 to 193.6), an interval that includes zero
- wave height, October-November 2025, CHES, cargo, 5-knot rule: 14.8 (−0.1 to 29.7), an interval that includes zero
- wide gap, October-November 2025, CHES, cargo, 5-knot rule: 17.1 (−0.1 to 34.3), an interval that includes zero
- other port, April-May 2026, MORE, cargo, 5-knot rule: Not estimable: only 3 days had 3 or more crossings, 0 of them with the rule on; 0 slow-zone days left out
- other port, April-May 2026, MORE, cargo, no 5-knot rule: Not estimable: only 3 days had 3 or more crossings, 0 of them with the rule on; 0 slow-zone days left out
- tankers, October-November 2025, CHES, tanker, 5-knot rule: Not estimable: only 3 days had 3 or more crossings, 0 of them with the rule on

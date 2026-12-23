# Design

Committed before any rule-on result was computed.

**Question.** How many minutes per 20 nautical miles does the seasonal 10-knot rule add for cargo ships at the Chesapeake entrance?

**Data.** Cargo ships (codes 70-79), 20 meters or longer, October 1 to November 8, 2025. The window ends November 8 because a voluntary slow zone covering part of the comparison water was announced on November 9.

**Outcome.** For each crossing, minutes per 20 miles inside (5 to 18 miles) minus outside (22 to 35 miles).

**Main estimate.** Daily averages, adjusted for direction and ship length using October. Regression on rule on or off, a seasonal slope and day of week. Newey-West errors, with a cutoff set by simulation to a true 5% false-positive rate.

**Left out.** Crossings within 6 hours of the switch. Crossings covering under 8 miles in either band. Time at anchor. No days: no voluntary slow zone overlapping the outside band was announced before November 9 (`docs/slow_zones.md`).

**Sample size.** One port and one switch. This is a single event, however many ships there are. Anything else that changed on November 1 could be mistaken for the rule.

**Secondary results.** Knots, log minutes, no seasonal slope, inside band only, tankers, tugs (in knots), a window ending November 6, a wider gap between bands, no government codes, wave height added.

Added 2026-12-22, before this commit: a window starting October 12. No slow-zone bulletin could be found for September 16 to October 8, 2025, so October 1 to 11 could not be confirmed clean (`docs/slow_zones.md`).

**Decision rule.** Smallest detectable effect from October: 12 minutes or less, go ahead. 12 to 20, add October and November 2024. Above 20, publish this window as descriptive only.

**Expected.** A 2020 government study of 2017 data implies about 33 minutes.

**Changes after this commit:** the season amendment below.

**Amendment, 2026-12-23.** Written after the first window's rule-on result (November 1 to 8, 2025) was seen and published, and before any rule-on row from April, May or another port was read. The code enforces the order: the season estimate reads rule-on rows only once this amendment is committed and pushed (`amendment_commit()` in `tenknots/crossings.py`).

*What is added.* The switch-off window, April 1 to May 31, 2026, at the Chesapeake. The rule is on until April 30 and off from May 1. The question and outcome are unchanged.

*Main and secondary results.* The rule below on slow ships outside was chosen **after the November result was seen**, by studying October's rule-off noise (`docs/noise.md`). So the window not yet seen carries the main result:
- **Main:** April-May alone, Chesapeake cargo. Same model as the first window: daily averages adjusted for direction and ship length using May, regression on rule on or off, a seasonal slope and day of week, Newey-West errors and a cutoff set by simulation.
- **Secondary:** both windows pooled, with a level and slope for each; and October-November alone under the new rules. The two windows should agree. If they disagree by more than their margins, that is the headline problem and leads the write-up.
- The first window's published result stays as published.

*How crossings are built.* Each window is built in one run, loading up to 7 extra days on each side where data exists, keeping only crossings dated inside the window (`tenknots/windows.py`).

*Left out, in addition to the original design.*
- Crawls: under 2 knots on average in either band (`is_slow_crawl`; 20 nm in over 600 minutes).
- Crossings touching where the loaded data starts or stops (`at_data_edge`): ships that stayed in the corridor past it.
- **Main specification only:** crossings under 5 knots in the outside band. These are ships waiting offshore, and in October they carried most of the noise. Every result is also reported without this rule. Because the rule is defined on the outside band, the published check is: the share of crossings under 5 knots outside on rule-on and rule-off days in each window. If it changes at the switch, the rule may be changing which ships are left out, and the result says so.
- Days with an announced voluntary slow zone in the outside band, counted from the announcement as before: Chesapeake, 0 days in April-May and 0 in October-November. October 1 to 11 still can't be confirmed clean, so the secondary window starting October 12 is repeated.

*Other ports.* New York and New Jersey, Delaware Bay and Morehead City are reported as extra results for April-May only, one port at a time: their October 1 to 11 can't be confirmed clean. Delaware Bay loses April 1 to 12 (12 days) to slow zones; the others lose none. All four ports share the same switch times, so this is one switch-off event, not four.

*Detectable effect, from rule-off days only* (`docs/season_gate.md`):

| Specification | 5-knot rule | Rule-off crossings | Smallest detectable | Cutoff |
|---|---|---|---|---|
| April-May 2026 alone (main) | yes | 672 | 15.4 minutes | 2.62 |
| April-May 2026 alone (main) | no | 697 | 16.6 minutes | 2.41 |
| Both windows pooled | yes | 1281 | 10.2 minutes | 2.54 |
| Both windows pooled | no | 1347 | 15.1 minutes | 2.47 |
| October-November alone | yes | 609 | 16.0 minutes | 3.14 |
| October-November alone | no | 650 | 27.8 minutes | 2.87 |

*Decision rule,* applied to April-May alone with the 5-knot rule: 12 minutes or less, continue; 12 to 20, continue and add April and May 2024; above 20, description only. Result: 15.4 minutes, so **continue, and add April and May 2024**.

*The 2024 extension, planned now.* April 1 to May 31, 2024, at the Chesapeake: the rule was on until April 30, 2024 and off from May 1. Loaded with 7 extra days on each side (March 25 to June 7, 2024) and built in one run with the same code, filters and rules, with the switch times moved back two years (on November 1, 2023, off May 1, 2024, at 04:00 UTC). Before any 2024 rule-on row is read, a slow-zone table for April and May 2024 is built from NOAA's bulletins and archived copies of its slow-zone page, with a source for every row. Days with an announced zone in the outside band are left out, and so are days that can't be confirmed clean (stricter than October 1 to 11, 2025, because this is an add-on). Then `gate()` is run on May 2024's rule-off rows and recorded. Reported: April-May 2024 alone, and April-May 2024 and 2026 pooled, each year with its own level and slope. Both are secondary. The main result stays April-May 2026 alone, as decided above, so the 2024 numbers can't change which result leads.

*Also reported, none of them the main result:* fake switches placed across November 28 to April 30, when the rule never changes, each with April-May's shape (30 days, then 31) and skipping excluded and unconfirmed days, with the share as large as the real estimate; the secondary results of the first window, repeated for each window; the whole season on against off, descriptive only, to show why it misleads; the share of miles over 10 knots, next to NOAA's 78% under 10 knots for the Chesapeake in 2018-2019; and container ships inferred from where they dock, reported as exploratory if fewer than 27 of 30 hand checks are right.

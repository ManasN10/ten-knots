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

**Changes after this commit:** none yet.

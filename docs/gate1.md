# Gate 1: October, Chesapeake

Written by `python -m tenknots.gate1`. Rule-off days only (October 1 to 31, 2025, local dates).
November files are counted but none of their speeds are read.

| Check | Pass when | Result | |
|---|---|---|---|
| Daily files | at least 35 of 39, and every day Oct 25 to Nov 8 | 39 of 39; Oct 25 to Nov 8 complete | **pass** |
| Traffic | at least 15 complete cargo crossings a day on average | 20.9 a day (fewest 13), 647 in all | **pass** |
| Reach | at least 80% of cargo crossings with an inside band also have an outside band | 97.3% of 672 | **pass** |
| Sense | median cargo speed 9 to 16 knots inside, 10 to 20 outside | 10.4 inside, 11.0 outside | **pass** |

Speeds are time-weighted averages over each band (miles divided by hours), not stopped time.
Cargo crossings within 6 hours of a switch are left out (6 in October).

All complete crossings in October, by ship group: cargo 647, pleasure 162, fishing 81, other 77, tug 77, passenger 41, government 38, tanker 33.

## Crossings that leave the official zone

The SQL draws the zone edge as one straight line (see [zones.md](zones.md)). Of the complete cargo crossings above, 3 (0.5%) have any position within 20 miles of the center that is outside NOAA's official polygon.

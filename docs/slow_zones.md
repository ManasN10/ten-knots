# Voluntary slow zones, October 1 to November 8, 2025

`data_ref/slow_zones.csv` lists every voluntary slow zone found near the four ports. `tenknots/slow_zones.py`
leaves out a port's whole local day when a zone's box overlaps that port's outside band (22 to 35 miles).

## Chesapeake result for this window

| Count from | Days left out | Why |
|---|---|---|
| Announcement (main) | none | East of Virginia Beach was announced Nov 9, after the window ends |
| Effective date (stricter) | Nov 7 and 8 | East of Virginia Beach took effect Nov 7. This is the "window ending November 6" secondary result |

The East of Ocean City zone (from Oct 26) is about 57 miles north of the Chesapeake center, well past the
35-mile outside band, so it doesn't touch this port. It does touch Delaware Bay.

## How each part of the window was checked

| Dates | Evidence |
|---|---|
| Oct 12 to 27 | NOAA bulletins of Oct 24 and Oct 27, 2025 list every active zone: only East of Portland, ME (from Oct 23) and East of Ocean City, MD (from Oct 26). Zones last about 15 days, so none near Virginia started Oct 9 or later |
| Oct 28 to Nov 8 | Bulletins listed in the CSV. East of Virginia Beach, effective Nov 7, announced Nov 9 |
| Oct 1 to 11 | **Not confirmed.** No NOAA bulletin or Coast Guard notice issued between Sep 16 and Oct 8, 2025 could be found, so a zone that started then and ended before Oct 24 can't be ruled out. Every Virginia zone found for 2025 falls in January to March or November to December |

Because October 1 to 11 couldn't be confirmed, the results also include a secondary estimate that leaves
those days out.

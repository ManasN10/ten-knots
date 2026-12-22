# Voluntary slow zones, October 1, 2025 to May 31, 2026

`data_ref/slow_zones.csv` lists every voluntary right whale slow zone found between Cape Hatteras and
New York in the season, with its box, dates, announcement time where known, and source. `tenknots/slow_zones.py`
leaves out a port's whole local day when a zone's box overlaps that port's outside band (ocean side, 22 to 35
miles). Counting starts when the zone was announced (main) or when it took effect (stricter check). When the
announcement time is unknown, the effective date is used for both.

![Slow-zone calendar](img/slow_zone_calendar.png)

The day-by-day table behind the chart is `docs/results/slow_zone_calendar.csv` (`python -m tenknots.slow_zones`).

## Days left out in the two windows

| Port | Switch-on window, Oct 1 to Nov 8 | Switch-off window, Apr 1 to May 31 |
|---|---|---|
| Chesapeake (CHES) | none (Nov 7 and 8 counting from the effective date). Oct 1 to 11 not confirmed | **none: clean** |
| Delaware Bay (DELB) | Oct 27 to Nov 8 (13 days; Oct 26 too, counting from the effective date). Oct 1 to 11 not confirmed | Apr 1 to 12 (12 days, East of Ocean City) |
| New York/New Jersey (NYNJ) | none. Oct 1 to 11 not confirmed | none: clean |
| Morehead City (MORE) | none. Oct 1 to 11 not confirmed | none: clean |

The switch-off window is clean at the Chesapeake, which the second estimate depends on. No ocean-side zone
reached Virginia between February 11 and the end of May.

## Where the dates come from

1. **NOAA's yearly summary.** NOAA published one for 2022 (`2022_DMAs_and_Right_Whale_Slow_Zones_508.pdf`).
   None was found for 2025 or 2026: the same file name pattern returns 404.
2. **NOAA Fisheries email bulletins** (content.govdelivery.com). Each lists every zone active on the day it was
   sent, with its box. 22 bulletins from October 27, 2025 to July 18, 2026 were read.
3. **Archived copies of NOAA's slow-zone page** (web.archive.org), which also lists every active zone. 38 copies
   from September 20, 2025 to June 11, 2026 were read.

A zone lasts 15 days, so a list taken on day D shows every zone that started in the 15 days before D. Lists no
more than 15 days apart therefore miss nothing. That holds for the whole season except two stretches:

| Dates | Why not confirmed |
|---|---|
| Oct 1 to 11, 2025 | No bulletin was found for zones starting Sep 16 to Oct 8. The archived page says "no current Slow Zones" all through October, but it also says so on Oct 26 and 29, when the bulletins show East of Portland, ME (from Oct 23) and East of Ocean City, MD (from Oct 26) active. The page apparently wasn't kept current during the October 2025 federal shutdown, so it can't clear these days. Every Virginia zone found falls in November to February. |
| Nov 14 to Dec 6, 2025 | No bulletin or archived page found lists zones that started Nov 14 to 21. At the Chesapeake most of these days are excluded anyway |

The first window's results already include a secondary estimate that leaves out October 1 to 11.

## Notes on the table

- **Announcement time** is the send time of the first bulletin found, used only when that bulletin went out
  within 3 days of the zone's start. Otherwise the announcement time is left blank and the effective date
  is used, which leaves out more days, never fewer.
- **East of Ocean City, March 8 to 23, 2026**: the northern boundary was published as 39°34′ N, almost
  certainly a typo for 38°34′ N, the edge of every other East of Ocean City box. It is kept as published. It
  overlaps Delaware Bay's outside band either way.
- **Cape Hatteras, January 19 to February 3, 2026**: the box as published runs from 34°57′ N to 37°27′ N. It
  reaches the Chesapeake's outside band.
- Zones off New England and south of Cape Hatteras are left out of the table: none comes within 100 miles of a port here.

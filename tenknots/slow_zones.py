"""Voluntary slow zones: which local days to leave out at each port.

A day is left out for a port when a slow-zone box overlaps that port's outside band (22 to 35 miles,
ocean side). Counting starts on the day the zone was announced (main) or took effect (stricter check).
If the announcement time is unknown, the effective date is used for both.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
import shapely

from tenknots import zones_check

ROOT = Path(__file__).resolve().parents[1]
SLOW = ROOT / "data_ref" / "slow_zones.csv"


def outside_band(z) -> shapely.Polygon:
    ring = shapely.Point(0, 0).buffer(35, 256).difference(shapely.Point(0, 0).buffer(22, 256))
    return ring.intersection(zones_check.implied_zone(z, radius=40.0))


def box(row, z) -> shapely.Polygon:
    x, y = zones_check.to_xy([row.south, row.north], [row.west, row.east], z.lat0, z.lon0)
    return shapely.box(min(x), min(y), max(x), max(y))


def excluded_days(zone_id: str, start: dt.date, end: dt.date, count_from: str = "announced") -> pd.DataFrame:
    """Local days in [start, end] to leave out for zone_id, with the slow zone responsible."""
    z = pd.read_csv(zones_check.ZONES).set_index("zone_id").loc[zone_id]
    band = outside_band(z)
    rows = []
    for r in pd.read_csv(SLOW).itertuples():
        overlap = box(r, z).intersection(band).area / band.area
        if overlap <= 0:
            continue
        first = pd.Timestamp(r.effective_start).date()
        if count_from == "announced" and isinstance(r.announced_at, str) and r.announced_at:
            first = pd.Timestamp(r.announced_at).date()
        last = pd.Timestamp(r.effective_end).date()
        for d in pd.date_range(max(first, start), min(last, end)).date:
            rows.append({"local_date": d, "slow_zone": r.name, "band_share_covered": round(float(overlap), 3)})
    out = pd.DataFrame(rows, columns=["local_date", "slow_zone", "band_share_covered"])
    return out.drop_duplicates("local_date").sort_values("local_date").reset_index(drop=True)


if __name__ == "__main__":
    for how in ["announced", "effective"]:
        d = excluded_days("CHES", dt.date(2025, 10, 1), dt.date(2025, 11, 8), how)
        print(how, len(d), list(map(str, d.local_date)), sorted(set(d.slow_zone)))

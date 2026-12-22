"""Write a small made-up season in NOAA's daily file format, for CI and for trying the pipeline.

    python -m tenknots.sample --out data_sample/src

Every ship is invented. Cargo ships cross the Chesapeake corridor at about 12 knots; when the rule is on
they slow to about 9.5 knots inside 18 miles, so the planted effect is roughly 26 extra minutes per 20 miles.
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
from pathlib import Path

import numpy as np
import zstandard

from tenknots.load import HEADER

LAT0, LON0 = 37.01025, -75.96403
START, END = dt.date(2025, 10, 1), dt.date(2025, 11, 8)
ON = dt.datetime(2025, 11, 1, 4)


def pos(r: float, bearing: float) -> tuple[float, float]:
    b = math.radians(bearing)
    return LON0 + r * math.sin(b) / 60 / math.cos(math.radians(LAT0)), LAT0 + r * math.cos(b) / 60


def crossing(rng, mmsi: int, t0: dt.datetime, vessel_type: int, length: int) -> list[str]:
    inbound = rng.random() < 0.5
    bearing = rng.uniform(85, 125)
    base = rng.normal(12.5, 1.2) if vessel_type < 80 else rng.normal(11.5, 1.0)
    rule = t0 >= ON
    rows, r, t = [], 38.0 if inbound else 1.0, t0
    while (r > 1.0) if inbound else (r < 38.0):
        v = base * (0.98 + 0.04 * rng.random())
        if r < 18 and rule and vessel_type < 90:
            v = min(v, rng.normal(9.5, 0.3))
        lon, lat = pos(r, bearing)
        rows.append(
            f"{mmsi},{t:%Y-%m-%d %H:%M:%S},{lon:.5f},{lat:.5f},{v:.1f},{bearing:.1f},{int(bearing)},"
            f"SAMPLE {mmsi % 1000},,,{vessel_type},0,{length},{length // 7},9.0,{vessel_type},A"
        )
        r += (-1 if inbound else 1) * v / 60
        t += dt.timedelta(minutes=1)
    return rows


def day_rows(day: dt.date, rng) -> list[str]:
    rows = []
    for k in range(int(rng.poisson(7))):
        start = dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=int(rng.integers(0, 1440)))
        vessel_type = int(rng.choice([70, 71, 79, 80, 52]))
        length = int(rng.choice([120, 200, 300])) if vessel_type != 52 else 30
        rows += crossing(rng, 366_000_000 + int(rng.integers(0, 400)), start, vessel_type, length)
    return sorted(rows, key=lambda s: s.split(",")[1])


def write(out: Path, seed: int = 7) -> list[Path]:
    rng = np.random.default_rng(seed)
    paths = []
    for i in range((END - START).days + 1):
        day = START + dt.timedelta(days=i)
        path = out / f"csv{day.year}" / f"ais-{day}.csv.zst"
        path.parent.mkdir(parents=True, exist_ok=True)
        body = ",".join(HEADER) + "\n" + "\n".join(day_rows(day, rng)) + "\n"
        path.write_bytes(zstandard.ZstdCompressor(level=19).compress(body.encode()))
        paths.append(path)
    return paths


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("data_sample/src"))
    a = p.parse_args(argv)
    paths = write(a.out)
    print(f"wrote {len(paths)} made-up days, {sum(x.stat().st_size for x in paths):,} bytes, to {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Daily mean significant wave height at NDBC buoy 44099 (Cape Henry), by local Eastern date.

    python -m tenknots.waves --year 2025
    python -m tenknots.waves --month 2026-04 --month 2026-05   # before the yearly file is published

Downloads the yearly standard-meteorology file (times in UTC) and writes data_ref/waves_44099.csv.
Missing heights are coded 99.00 by NDBC and are dropped.
"""

from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
URL = "https://www.ndbc.noaa.gov/data/historical/stdmet/44099h{year}.txt.gz"
# Months of a year whose yearly file is not out yet. NDBC marks these as not yet fully quality-controlled.
URL_MONTH = "https://www.ndbc.noaa.gov/data/stdmet/{abbr}/44099{month}{year}.txt.gz"
OUT = ROOT / "data_ref" / "waves_44099.csv"
HOURLY = ROOT / "data_ref" / "waves_44099_hourly.csv"


def readings(path: Path) -> pd.DataFrame:
    d = pd.read_csv(path, sep=r"\s+", comment="#", header=None, usecols=range(9),
                    names=["yr", "mo", "dy", "hr", "mn", "wdir", "wspd", "gst", "wvht"])  # fmt: skip
    d = d[d.wvht < 99].copy()
    d["utc"] = pd.to_datetime(
        d[["yr", "mo", "dy", "hr", "mn"]].set_axis(["year", "month", "day", "hour", "minute"], axis=1)
    )
    return d


def hourly(path: Path) -> pd.DataFrame:
    """One row per UTC hour: mean significant wave height of that hour's readings (usually two)."""
    d = readings(path)
    d["hour_utc"] = d.utc.dt.floor("h")
    out = d.groupby("hour_utc").wvht.agg(wave_height_m="mean", readings="size").reset_index()
    out["wave_height_m"] = out.wave_height_m.round(3)
    return out


def daily(*paths: Path) -> pd.DataFrame:
    """One row per local Eastern day, from all files together: NDBC's files split at UTC boundaries, so a local
    day at the edge of a file has readings in two files."""
    d = pd.concat([readings(p) for p in paths])
    d["local_date"] = d.utc.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.date
    out = d.groupby("local_date").wvht.agg(wave_height_m="mean", readings="size").reset_index()
    out["wave_height_m"] = out.wave_height_m.round(3)
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--year", type=int, action="append", default=[])
    p.add_argument("--month", action="append", default=[], help="YYYY-MM, from NDBC's monthly files")
    p.add_argument("--raw", type=Path, default=ROOT / "data" / "ref_dl" / "ndbc")
    a = p.parse_args(argv)
    raws, hours = [], []
    for year in a.year:
        raw = a.raw / f"44099h{year}.txt.gz"
        if not raw.exists():
            raw.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(URL.format(year=year), raw)
        raws.append(raw)
        hours.append(hourly(raw))
    for ym in a.month:
        year, month = map(int, ym.split("-"))
        abbr = pd.Timestamp(year=year, month=month, day=1).strftime("%b")
        raw = a.raw / f"44099{month}{year}.txt.gz"
        if not raw.exists():
            raw.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(URL_MONTH.format(abbr=abbr, month=month, year=year), raw)
        raws.append(raw)
        hours.append(hourly(raw))
    if not raws:
        raise SystemExit("give --year or --month")
    h = pd.concat(hours)
    if HOURLY.exists():
        old = pd.read_csv(HOURLY, parse_dates=["hour_utc"])
        h = pd.concat([old[~old.hour_utc.isin(h.hour_utc)], h])
    h.sort_values("hour_utc").to_csv(HOURLY, index=False, date_format="%Y-%m-%d %H:%M:%S")
    new = daily(*raws)
    if OUT.exists():
        old = pd.read_csv(OUT, parse_dates=["local_date"])
        old["local_date"] = old.local_date.dt.date
        new = pd.concat([old[~old.local_date.isin(new.local_date)], new])
    new.sort_values("local_date").to_csv(OUT, index=False)
    print(f"{len(new)} days in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

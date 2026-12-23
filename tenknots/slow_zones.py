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
SLOW_2024 = ROOT / "data_ref" / "slow_zones_2024.csv"  # spring 2024, for the 2024 extension


def outside_band(z) -> shapely.Polygon:
    ring = shapely.Point(0, 0).buffer(35, 256).difference(shapely.Point(0, 0).buffer(22, 256))
    return ring.intersection(zones_check.implied_zone(z, radius=40.0))


def box(row, z) -> shapely.Polygon:
    x, y = zones_check.to_xy([row.south, row.north], [row.west, row.east], z.lat0, z.lon0)
    return shapely.box(min(x), min(y), max(x), max(y))


def excluded_days(
    zone_id: str, start: dt.date, end: dt.date, count_from: str = "announced", table: Path = SLOW
) -> pd.DataFrame:
    """Local days in [start, end] to leave out for zone_id, with the slow zone responsible."""
    z = pd.read_csv(zones_check.ZONES).set_index("zone_id").loc[zone_id]
    band = outside_band(z)
    rows = []
    for r in pd.read_csv(table).itertuples():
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


# ---------- season calendar (piece 4, step 2) ----------

PORTS = ["CHES", "DELB", "NYNJ", "MORE"]
SEASON = (dt.date(2025, 10, 1), dt.date(2026, 5, 31))
WINDOWS = {"switch-on (Oct 1 to Nov 8)": (dt.date(2025, 10, 1), dt.date(2025, 11, 8)),
           "switch-off (Apr 1 to May 31)": (dt.date(2026, 4, 1), dt.date(2026, 5, 31))}  # fmt: skip
# Periods the sources could not cover (docs/slow_zones.md). A zone could have been active on these days
# without any bulletin or archived page found that lists it.
UNCONFIRMED = [
    (dt.date(2025, 10, 1), dt.date(2025, 10, 11), "no bulletin found for zones starting Sep 16 to Oct 8, and "
     "NOAA's page was not kept current during the October 2025 shutdown"),
    (dt.date(2025, 11, 14), dt.date(2025, 12, 6), "no bulletin or archived page found for zones starting "
     "Nov 14 to 21"),
]  # fmt: skip


OVERLAP = ROOT / "data_ref" / "slow_zone_overlap.csv"


def write_overlap(path: Path = OVERLAP) -> pd.DataFrame:
    """Which slow zones touch which port's outside band, and how much of it. dbt joins dates to this."""
    rows = []
    zones = pd.read_csv(zones_check.ZONES).set_index("zone_id")
    for port in PORTS:
        band = outside_band(zones.loc[port])
        for r in pd.read_csv(SLOW).itertuples():
            share = box(r, zones.loc[port]).intersection(band).area / band.area
            if share > 0:
                rows.append({"name": r.name, "effective_start": r.effective_start, "zone_id": port,
                             "band_share_covered": round(float(share), 3)})  # fmt: skip
    out = pd.DataFrame(rows)
    out.to_csv(path, index=False)
    return out


def calendar() -> pd.DataFrame:
    """One row per port and local day: clean, excluded, excluded only from the effective date, or not confirmed."""
    days = pd.date_range(*SEASON).date
    out = []
    for port in PORTS:
        main = set(excluded_days(port, *SEASON, "announced").local_date)
        strict = set(excluded_days(port, *SEASON, "effective").local_date)
        for d in days:
            if d in main:
                s = "excluded"
            elif d in strict:
                s = "excluded counting from effective date only"
            elif any(a <= d <= b for a, b, _ in UNCONFIRMED):
                s = "not confirmed"
            else:
                s = "clean"
            out.append({"zone_id": port, "local_date": d, "status": s})
    return pd.DataFrame(out)


def write_calendar(out_dir: Path = ROOT / "docs") -> pd.DataFrame:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    cal = calendar()
    order = ["clean", "not confirmed", "excluded counting from effective date only", "excluded"]
    colors = ["#e5e7eb", "#fde68a", "#93c5fd", "#1d4ed8"]
    grid = cal.pivot(index="zone_id", columns="local_date", values="status").loc[PORTS].map(order.index)
    fig, ax = plt.subplots(figsize=(11, 2.6))
    ax.imshow(grid.values, aspect="auto", cmap=ListedColormap(colors), vmin=-0.5, vmax=3.5, interpolation="none")
    days = list(grid.columns)
    ticks = [i for i, d in enumerate(days) if d.day == 1]
    ax.set_xticks(ticks, [days[i].strftime("%b %Y") if days[i].month in (10, 1) else days[i].strftime("%b")
                          for i in ticks])  # fmt: skip
    ax.set_yticks(range(len(PORTS)), PORTS)
    for d in (dt.date(2025, 11, 1), dt.date(2026, 5, 1)):
        ax.axvline(days.index(d) - 0.5, color="#111827", lw=1)
    for name, (a, b) in WINDOWS.items():
        ax.axvspan(days.index(a) - 0.5, days.index(b) + 0.5, ymin=1.0, ymax=1.06, color="#111827", clip_on=False)
    ax.set_title("Voluntary slow zones over each port's outside band, by local day (black bars: the two windows)",
                 loc="left", fontsize=10, pad=12)  # fmt: skip
    ax.legend(handles=[Patch(color=c, label=o) for c, o in zip(colors, order)], loc="upper center",
              bbox_to_anchor=(0.5, -0.18), ncol=4, frameon=False, fontsize=8)  # fmt: skip
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    (out_dir / "img").mkdir(parents=True, exist_ok=True)
    for ext in ("png", "svg"):
        fig.savefig(out_dir / "img" / f"slow_zone_calendar.{ext}", dpi=140)
    plt.close(fig)
    cal.to_csv(out_dir / "results" / "slow_zone_calendar.csv", index=False)
    return cal


if __name__ == "__main__":
    for how in ["announced", "effective"]:
        d = excluded_days("CHES", dt.date(2025, 10, 1), dt.date(2025, 11, 8), how)
        print(how, len(d), list(map(str, d.local_date)), sorted(set(d.slow_zone)))
    cal = write_calendar()
    write_overlap()
    for (port, status), n in cal.groupby(["zone_id", "status"]).size().items():
        print(port, status, n)

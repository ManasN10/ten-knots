"""Compare each zone in data_ref/zones.csv with NOAA's official polygon.

    python -m tenknots.zones_check --start 2025-10-01 --end 2025-10-31

The SQL treats a zone as: within 20 miles of the center, on the ocean side of one straight line.
The official polygons also follow the coast, so the straight-line zone covers some land. Land does
not matter to a ship, so two numbers are reported for each port:

- missed water: official area outside the straight-line zone, as a share of the official area
- extra moving positions: real positions of moving ships (1 knot or more, rule-off October only) inside the
  straight-line zone but outside the official one, as a share of moving positions inside the official zone.
  Moving only, because ships tied up in harbors on the land side of the coast report every minute all day
  and would swamp the count without ever making a crossing.

Writes docs/zones.md and docs/img/zones_<port>.png.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry import Point, Polygon  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ZONES = ROOT / "data_ref" / "zones.csv"
OFFICIAL = ROOT / "data_ref" / "sma_official.geojson"
RADIUS = 20.0
TOLERANCE = 0.03


def to_xy(lat, lon, lat0, lon0):
    """Local flat projection in nautical miles, centered on the zone. Good to well under 1% at 20 miles."""
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    return (lon - lon0) * 60 * math.cos(math.radians(lat0)), (lat - lat0) * 60


def implied_zone(z, radius: float = RADIUS) -> Polygon:
    """Disc of `radius` miles (20 by default), cut by the line from a to b, keeping the right-hand (ocean) side."""
    ax, ay = to_xy(z.lat_a, z.lon_a, z.lat0, z.lon0)
    bx, by = to_xy(z.lat_b, z.lon_b, z.lat0, z.lon0)
    dx, dy = float(bx - ax), float(by - ay)
    n = math.hypot(dx, dy)
    dx, dy = dx / n, dy / n
    big = 200.0
    # right-hand side of travel from a to b is direction (dy, -dx); same sign as the SQL's is_seaward test
    p0 = (float(ax) - big * dx, float(ay) - big * dy)
    p1 = (float(ax) + big * dx, float(ay) + big * dy)
    half = Polygon([p0, p1, (p1[0] + big * dy, p1[1] - big * dx), (p0[0] + big * dy, p0[1] - big * dx)])
    return Point(0, 0).buffer(radius, 256).intersection(half)


def official_zones() -> dict[str, list]:
    g = json.loads(OFFICIAL.read_text())
    return {f["properties"]["zone_id"]: f["geometry"]["coordinates"][0] for f in g["features"]}


def is_seaward_sql(z, lat, lon):
    """The exact test in sql/crossings.sql, step 2."""
    return (z.lat_b - z.lat_a) * (lon - z.lon_a) - (z.lon_b - z.lon_a) * (lat - z.lat_a) > 0


def positions(data: Path, start: dt.date, end: dt.date, z) -> pd.DataFrame:
    """Ship positions (20 m and longer, moving or not) within 20 miles of the center, one per ship-minute."""
    files = [
        data / "bronze" / f"date={d}" / "part-0.parquet"
        for d in pd.date_range(start, end).date
        if (data / "bronze" / f"date={d}" / "part-0.parquet").exists()
    ]
    if not files:
        return pd.DataFrame(columns=["latitude", "longitude"])
    names = ", ".join(f"'{f.as_posix()}'" for f in files)
    dlat, dlon = RADIUS / 60, RADIUS / 60 / math.cos(math.radians(z.lat0))
    return duckdb.sql(f"""
        SELECT mmsi, date_trunc('minute', base_date_time) AS m, round(latitude, 4) AS latitude,
               round(longitude, 4) AS longitude, max(sog) AS sog
        FROM read_parquet([{names}])
        WHERE length >= 20
          AND latitude BETWEEN {z.lat0 - dlat} AND {z.lat0 + dlat}
          AND longitude BETWEEN {z.lon0 - dlon} AND {z.lon0 + dlon}
        GROUP BY ALL
    """).df()


def compare(zone_id: str, z, ring, pings: pd.DataFrame, img: Path) -> dict:
    ox, oy = to_xy([p[1] for p in ring], [p[0] for p in ring], z.lat0, z.lon0)
    official = shapely.make_valid(Polygon(np.column_stack([ox, oy])))
    implied = implied_zone(z)
    missed = official.difference(implied).area / official.area

    px, py = to_xy(pings.latitude, pings.longitude, z.lat0, z.lon0)
    within = np.hypot(px, py) <= RADIUS
    in_off = shapely.contains_xy(official, px, py) & within
    in_imp = shapely.contains_xy(implied, px, py) & within
    sql_side = is_seaward_sql(z, pings.latitude.to_numpy(), pings.longitude.to_numpy()) & within
    moving = pings.sog.fillna(0).to_numpy() >= 1
    extra_all = int((in_imp & ~in_off).sum())
    extra = int((in_imp & ~in_off & moving).sum())
    lost = int((in_off & ~in_imp & moving).sum())
    n_off = int((in_off & moving).sum())

    fig, ax = plt.subplots(figsize=(6, 6))
    if len(px):
        sel = within
        ax.scatter(px[sel], py[sel], s=0.2, c="#9aa5b1", alpha=0.25, linewidths=0, rasterized=True)
        ex = in_imp & ~in_off & moving
        ax.scatter(px[ex], py[ex], s=1.5, c="#c2410c", linewidths=0, label="extra (moving)")
    for geom, color, label in [(official, "#0f766e", "official"), (implied, "#1d4ed8", "zones.csv")]:
        for g in getattr(geom, "geoms", [geom]):
            if g.geom_type == "Polygon":
                x, y = g.exterior.xy
                ax.plot(x, y, color=color, lw=1.4, label=label)
                label = None
    ax.set_aspect("equal")
    ax.set_xlim(-RADIUS - 2, RADIUS + 2)
    ax.set_ylim(-RADIUS - 2, RADIUS + 2)
    ax.set_xlabel("miles east of center")
    ax.set_ylabel("miles north of center")
    ax.set_title(f"{zone_id}: official zone and the straight-line zone")
    ax.legend(loc="lower left", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(img, dpi=110)
    plt.close(fig)

    return {
        "zone_id": zone_id,
        "official_nm2": official.area,
        "implied_nm2": implied.area,
        "missed_water": missed,
        "moving_positions_official": n_off,
        "extra_positions_any_speed": extra_all,
        "extra_moving_positions": extra,
        "extra_share": extra / n_off if n_off else float("nan"),
        "lost_moving_positions": lost,
        "lost_share": lost / n_off if n_off else float("nan"),
        "sql_disagreements": int((sql_side != in_imp).sum()),
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=dt.date.fromisoformat, default=dt.date(2025, 10, 1))
    p.add_argument("--end", type=dt.date.fromisoformat, default=dt.date(2025, 10, 31))
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--out", type=Path, default=ROOT / "docs")
    a = p.parse_args(argv)
    if a.end >= dt.date(2025, 11, 1):
        raise SystemExit("zones_check uses rule-off days only: --end must be before 2025-11-01")
    zones = pd.read_csv(ZONES).set_index("zone_id")
    rings = official_zones()
    (a.out / "img").mkdir(parents=True, exist_ok=True)
    rows = []
    for zone_id, z in zones.iterrows():
        pings = positions(a.data, a.start, a.end, z)
        rows.append(compare(zone_id, z, rings[zone_id], pings, a.out / "img" / f"zones_{zone_id}.png"))
        print(rows[-1])
    df = pd.DataFrame(rows)
    df.to_csv(a.out / "zones_check.csv", index=False)
    (a.out / "zones.md").write_text(report(df, a.start, a.end))
    return 0


NOTES = {
    "CHES": "Extra positions are in inlets and sheltered water behind the Virginia Beach shore, south of Cape Henry.",
    "NYNJ": "Extra positions are in Sandy Hook Bay, the Shrewsbury River and the channels behind the Rockaways.",
    "DELB": "Extra positions are in Cape May Harbor and canal, and Lewes harbor. The legal line has a second "
    "segment from Harbor of Refuge Light to Cape Henlopen, which one straight line can't follow.",
    "MORE": "The coast turns north at Cape Lookout, so no single line through Beaufort Inlet keeps the water "
    "to its northeast. The chosen line (5 degrees north of east) misses the least traffic of any angle tried.",
}


def report(df: pd.DataFrame, start: dt.date, end: dt.date) -> str:
    lines = [
        "# Zones checked against NOAA's official shapes",
        "",
        "Written by `python -m tenknots.zones_check`. Official polygons: `data_ref/sma_official.geojson`, from NOAA",
        "Fisheries (InPort item 70994). Ship positions: "
        f"{start} to {end}, ships 20 m and longer, one per ship-minute, moving at 1 knot or more.",
        "",
        "The SQL keeps a zone as a 20-mile disc cut by one straight line. The official shapes also follow the",
        "coast, so the straight-line zone always covers some land, which is why its area is larger. Land doesn't",
        "matter to ships, so the useful numbers are the water it misses and the moving ships it wrongly adds.",
        "",
        "| Port | Official area (sq nm) | Straight-line area (sq nm) | Official water missed | Moving positions "
        "missed | Moving positions added | Within 3%? |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in df.itertuples():
        ok = r.missed_water <= TOLERANCE and r.extra_share <= TOLERANCE and r.lost_share <= TOLERANCE
        lines.append(
            f"| {r.zone_id} | {r.official_nm2:.0f} | {r.implied_nm2:.0f} | {r.missed_water:.1%} | "
            f"{r.lost_share:.1%} | {r.extra_share:.1%} | {'yes' if ok else 'no, explained below'} |"
        )
    lines += ["", "## Differences", ""]
    lines += [f"- **{r.zone_id}.** {NOTES[r.zone_id]}" for r in df.itertuples()]
    lines += [
        "",
        "For CHES, NYNJ and DELB the straight line misses no official water. Every added position is in sheltered",
        "water behind the shore, reached through small inlets that cargo ships can't use. Ships there could still",
        "start a crossing, so gate 1 also reports the share of complete cargo crossings that leave the official",
        "zone.",
        "",
        "Maps: " + ", ".join(f"[{z}](img/zones_{z}.png)" for z in df.zone_id),
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())

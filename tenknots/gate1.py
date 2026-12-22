"""Gate 1: is October's Chesapeake data good enough to go on? Rule-off days only.

    python -m tenknots.gate1

Reads data/manifest.csv and data/silver/fct_zone_crossing (written sealed by tenknots.crossings), and reruns
the crossing SQL over October for the reach check, which needs crossings that missed one band.
Writes docs/gate1.md and docs/gate1.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

from tenknots import crossings, load, zones_check

ROOT = Path(__file__).resolve().parents[1]
START, END = dt.date(2025, 10, 1), dt.date(2025, 10, 31)
WINDOW = (dt.date(2025, 10, 1), dt.date(2025, 11, 8))


def files_check(data: Path) -> dict:
    manifest = load.read_manifest(data)
    days = load.dates(*WINDOW)
    ok = [d for d in days if load.is_done(data, d, manifest)]
    late = load.dates(dt.date(2025, 10, 25), WINDOW[1])
    return {
        "files_ok": len(ok),
        "files_expected": len(days),
        "late_window_complete": all(d in ok for d in late),
        "pass": len(ok) >= 35 and all(d in ok for d in late),
    }


def crossing_checks(data: Path, zone: str) -> tuple[dict, pd.DataFrame]:
    fct = pd.read_parquet(
        data / "silver" / "fct_zone_crossing" / f"zone_id={zone}",
        filters=[("rule_on", "==", False), ("local_date", ">=", START), ("local_date", "<=", END)],
    )
    assert not fct.rule_on.any()
    cargo = fct[(fct.ship_group == "cargo") & ~fct.near_switch]
    per_day = cargo.groupby("local_date").size().reindex(pd.date_range(START, END).date, fill_value=0)

    # Reach: rebuild per-crossing band miles, including crossings that missed a band
    spark = crossings.spark_session("gate1")
    crossings.build(spark, data, START, END, [zone], include_rule_on=False)
    bands = spark.sql(f"""
        WITH agg AS (
          SELECT zone_id, mmsi, crossing_no, MAX(vessel_type) AS vessel_type,
                 MIN(ts) AS started_at, MAX(ts) AS ended_at, MAX(on_utc) AS on_utc, MAX(off_utc) AS off_utc,
                 SUM(CASE WHEN band = 'inside' AND is_new = 0 AND NOT is_stopped THEN step_nm ELSE 0 END) AS in_nm,
                 SUM(CASE WHEN band = 'outside' AND is_new = 0 AND NOT is_stopped THEN step_nm ELSE 0 END) AS out_nm
          FROM int_crossings GROUP BY zone_id, mmsi, crossing_no
        ), timed AS (
          SELECT *, TIMESTAMP_SECONDS((UNIX_TIMESTAMP(started_at) + UNIX_TIMESTAMP(ended_at)) DIV 2) AS mid_at
          FROM agg
        )
        SELECT in_nm, out_nm FROM timed
        WHERE vessel_type BETWEEN 70 AND 79 AND mid_at < on_utc
          AND TO_DATE(FROM_UTC_TIMESTAMP(mid_at, 'America/New_York')) BETWEEN DATE'{START}' AND DATE'{END}'
          AND in_nm >= 8""").toPandas()

    # Complete cargo crossings that leave the official zone within 20 miles of the center
    pts = spark.sql(f"""
        SELECT c.mmsi, c.crossing_no, c.lat, c.lon
        FROM int_crossings c
        JOIN kept_crossings k USING (zone_id, mmsi, crossing_no)
        WHERE k.ship_group = 'cargo' AND NOT k.near_switch AND c.nm <= {zones_check.RADIUS}""").toPandas()
    spark.stop()

    z = pd.read_csv(zones_check.ZONES).set_index("zone_id").loc[zone]
    ring = zones_check.official_zones()[zone]
    ox, oy = zones_check.to_xy([p[1] for p in ring], [p[0] for p in ring], z.lat0, z.lon0)
    official = shapely.make_valid(shapely.Polygon(np.column_stack([ox, oy])))
    px, py = zones_check.to_xy(pts.lat, pts.lon, z.lat0, z.lon0)
    pts["inside_official"] = shapely.contains_xy(official, px, py) | ~np.isfinite(px)
    left = pts.groupby(["mmsi", "crossing_no"]).inside_official.all()

    med_in = float(cargo.in_avg_speed_time.median())
    med_out = float(cargo.out_avg_speed_time.median())
    reach = float((bands.out_nm >= 8).mean()) if len(bands) else float("nan")
    result = {
        "zone": zone,
        "days": len(per_day),
        "cargo_crossings": int(len(cargo)),
        "cargo_per_day": float(per_day.mean()),
        "cargo_per_day_min": int(per_day.min()),
        "traffic_pass": bool(per_day.mean() >= 15),
        "cargo_with_inside_band": int(len(bands)),
        "reach": reach,
        "reach_pass": bool(reach >= 0.80),
        "median_inside_knots": med_in,
        "median_outside_knots": med_out,
        "sense_pass": bool(9 <= med_in <= 16 and 10 <= med_out <= 20),
        "all_crossings": int(len(fct)),
        "cargo_near_switch": int(((fct.ship_group == "cargo") & fct.near_switch).sum()),
        "crossings_by_group": {k: int(v) for k, v in fct[~fct.near_switch].ship_group.value_counts().items()},
        "cargo_leaving_official_zone": int((~left).sum()),
        "cargo_leaving_official_zone_share": float((~left).mean()) if len(left) else float("nan"),
    }
    return result, per_day


def report(files: dict, r: dict) -> str:
    def mark(ok):
        return "**pass**" if ok else "**FAIL**"

    groups = ", ".join(f"{k} {v}" for k, v in sorted(r["crossings_by_group"].items(), key=lambda x: -x[1]))
    return "\n".join(
        [
            "# Gate 1: October, Chesapeake",
            "",
            "Written by `python -m tenknots.gate1`. Rule-off days only (October 1 to 31, 2025, local dates).",
            "November files are counted but none of their speeds are read.",
            "",
            "| Check | Pass when | Result | |",
            "|---|---|---|---|",
            f"| Daily files | at least 35 of 39, and every day Oct 25 to Nov 8 | {files['files_ok']} of "
            f"{files['files_expected']}; Oct 25 to Nov 8 {'complete' if files['late_window_complete'] else 'gaps'}"
            f" | {mark(files['pass'])} |",
            f"| Traffic | at least 15 complete cargo crossings a day on average | {r['cargo_per_day']:.1f} a day "
            f"(fewest {r['cargo_per_day_min']}), {r['cargo_crossings']} in all | {mark(r['traffic_pass'])} |",
            f"| Reach | at least 80% of cargo crossings with an inside band also have an outside band | "
            f"{r['reach']:.1%} of {r['cargo_with_inside_band']} | {mark(r['reach_pass'])} |",
            f"| Sense | median cargo speed 9 to 16 knots inside, 10 to 20 outside | {r['median_inside_knots']:.1f} "
            f"inside, {r['median_outside_knots']:.1f} outside | {mark(r['sense_pass'])} |",
            "",
            "Speeds are time-weighted averages over each band (miles divided by hours), not stopped time.",
            f"Cargo crossings within 6 hours of a switch are left out ({r['cargo_near_switch']} in October).",
            "",
            f"All complete crossings in October, by ship group: {groups}.",
            "",
            "## Crossings that leave the official zone",
            "",
            "The SQL draws the zone edge as one straight line (see [zones.md](zones.md)). Of the complete cargo "
            f"crossings above, {r['cargo_leaving_official_zone']} ({r['cargo_leaving_official_zone_share']:.1%}) "
            "have any position within 20 miles of the center that is outside NOAA's official polygon.",
            "",
        ]
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--zone", default="CHES")
    p.add_argument("--out", type=Path, default=ROOT / "docs")
    a = p.parse_args(argv)
    files = files_check(a.data)
    r, per_day = crossing_checks(a.data, a.zone)
    r["files"] = files
    r["pass"] = bool(files["pass"] and r["traffic_pass"] and r["reach_pass"] and r["sense_pass"])
    (a.out / "gate1.json").write_text(json.dumps(r, indent=2, default=str) + "\n")
    (a.out / "gate1.md").write_text(report(files, r))
    print(json.dumps(r, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

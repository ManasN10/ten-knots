"""Main and secondary results from DESIGN.md, for the Chesapeake on_switch window.

    python -m tenknots.estimate

Needs the crossing job run with --include-rule-on (main and wide_gap variants), so DESIGN.md must already be
committed and pushed. Writes data/gold/effects.json and data/gold/effects.csv.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from tenknots import crossings, inference

ROOT = Path(__file__).resolve().parents[1]
ZONE = "CHES"
WINDOW = tuple(pd.Timestamp(d).date() for d in inference.WINDOWS["on_switch"])
WAVES = ROOT / "data_ref" / "waves_44099.csv"
GOV_CODES = (35, 55)


def load_crossings(silver: Path, zone: str = ZONE) -> pd.DataFrame:
    return pd.read_parquet(
        silver / "fct_zone_crossing" / f"zone_id={zone}",
        filters=[("local_date", ">=", WINDOW[0]), ("local_date", "<=", WINDOW[1])],
    )


def government_mmsi(data: Path, zone: str = ZONE) -> set[int]:
    """Ships that reported a government or law-enforcement code (35, 55) anywhere near the port in the window."""
    z = pd.read_csv(crossings.ZONES).set_index("zone_id").loc[zone]
    days = pd.date_range(WINDOW[0] - dt.timedelta(days=1), WINDOW[1] + dt.timedelta(days=1)).date
    files = [data / "bronze" / f"date={d}" / "part-0.parquet" for d in days]
    names = ", ".join(f"'{f.as_posix()}'" for f in files if f.exists())
    q = f"""SELECT DISTINCT mmsi FROM read_parquet([{names}])
            WHERE vessel_type IN {GOV_CODES} AND latitude BETWEEN {z.lat0 - 1.5} AND {z.lat0 + 1.5}
              AND longitude BETWEEN {z.lon0 - 2} AND {z.lon0 + 2}"""
    return {int(r[0]) for r in duckdb.sql(q).fetchall()}


def estimate_with(x: pd.DataFrame, extra: pd.Series, trend: bool = True, **kw) -> dict:
    """inference.estimate with one more daily column in the regression (e.g. wave height)."""
    d = inference.daily_series(x, **kw)
    d = d[d.index.isin(extra.dropna().index)]
    X = inference.design(d.index, d["rule_on"], d["window"], trend)
    X = np.column_stack([X, extra.reindex(d.index).to_numpy(float)])
    day = inference._days(d.index)
    L = inference._lags(len(d))
    noise = inference.rule_off_noise(d)
    crit, mde = inference.calibrate(X, day, L, noise)
    b, se = inference.newey_west(X, d["mean"], day, L)
    b, se = float(b[0]), float(se[0])
    return {"days": len(d), "days_on": int(d["rule_on"].sum()), "effect": b, "low": b - crit * se,
            "high": b + crit * se, "cutoff": crit, "detectable": mde, **noise}  # fmt: skip


def used(x: pd.DataFrame, exclude=()) -> int:
    k = x[~x.near_switch & ~pd.to_datetime(x.local_date).isin(pd.to_datetime(list(exclude)))]
    return int(len(k))


def row(name, group, outcome, unit, r, n, note=""):
    keep = ["effect", "low", "high", "cutoff", "days", "days_on", "detectable", "sd_day", "sd_noise"]
    out = {"name": name, "group": group, "outcome": outcome, "unit": unit, "window": "on_switch",
           **{k: (float(r[k]) if np.isfinite(r[k]) else None) for k in keep}, "crossings": n, "note": note}  # fmt: skip
    if r["days_on"] == 0 or not (np.isfinite(r["low"]) and np.isfinite(r["high"])):
        why = (f"Not estimable: only {r['days']} days had 3 or more crossings, {r['days_on']} of them with the "
               "rule on")  # fmt: skip
        out.update({"effect": None, "low": None, "high": None, "note": "; ".join(x for x in (why, note) if x)})
    return out


def run(data: Path) -> tuple[list[dict], dict]:
    allx = load_crossings(crossings.silver_dir(data))
    if not allx.rule_on.any():
        raise SystemExit("No rule-on rows: run the crossing job with --include-rule-on first.")
    cargo = allx[allx.ship_group == "cargo"]
    minutes = "elapsed_minutes_per_20nm"
    out = []

    out.append(row("main", "cargo", minutes, "minutes per 20 nm", inference.estimate(cargo), used(cargo)))
    out.append(row("knots", "cargo", "avg_speed_time", "knots (slower is negative)",
                   inference.estimate(cargo, outcome="avg_speed_time"), used(cargo)))  # fmt: skip

    logx = cargo.copy()
    for side in ("in_", "out_"):
        logx[side + minutes] = np.log(logx[side + minutes])
    r = inference.estimate(logx)
    r = {**r, **{k: 100 * (np.exp(r[k]) - 1) for k in ("effect", "low", "high", "detectable")}}
    out.append(row("log_minutes", "cargo", "log " + minutes, "percent", r, used(cargo)))

    out.append(row("no_seasonal_slope", "cargo", minutes, "minutes per 20 nm",
                   inference.estimate(cargo, trend=False), used(cargo)))  # fmt: skip

    inside = cargo.copy()
    inside["out_" + minutes] = 0.0
    out.append(row("inside_only", "cargo", "in_" + minutes, "minutes per 20 nm", inference.estimate(inside),
                   used(cargo), "Outside column set to a constant"))  # fmt: skip

    tank = allx[allx.ship_group == "tanker"]
    out.append(row("tankers", "tanker", minutes, "minutes per 20 nm", inference.estimate(tank), used(tank)))
    tug = allx[allx.ship_group == "tug"]
    out.append(row("tugs_knots", "tug", "avg_speed_time", "knots (slower is negative)",
                   inference.estimate(tug, outcome="avg_speed_time"), used(tug)))  # fmt: skip

    ex = pd.date_range("2025-11-07", "2025-11-08")
    out.append(row("window_ends_nov_6", "cargo", minutes, "minutes per 20 nm", inference.estimate(cargo, exclude=ex),
                   used(cargo, ex), "Slow zone east of Virginia Beach took effect Nov 7"))  # fmt: skip

    ex = pd.date_range("2025-10-01", "2025-10-11")
    out.append(row("window_starts_oct_12", "cargo", minutes, "minutes per 20 nm",
                   inference.estimate(cargo, exclude=ex), used(cargo, ex),
                   "October 1 to 11 not confirmed free of slow zones"))  # fmt: skip

    wide_dir = crossings.silver_dir(data, "wide_gap")
    if (wide_dir / "fct_zone_crossing" / f"zone_id={ZONE}").exists():
        wide = load_crossings(wide_dir)
        wide = wide[wide.ship_group == "cargo"]
        out.append(row("wide_gap", "cargo", minutes, "minutes per 20 nm", inference.estimate(wide), used(wide),
                       "Inside 5-15, outside 25-35, at least 6 miles each"))  # fmt: skip

    gov = government_mmsi(data)
    nogov = cargo[~cargo.mmsi.isin(gov)]
    hit = int(cargo.mmsi.isin(gov).groupby(cargo.mmsi).any().sum())
    out.append(row("no_government_codes", "cargo", minutes, "minutes per 20 nm", inference.estimate(nogov),
                   used(nogov), f"{len(gov)} ships reported code 35 or 55 nearby; {hit} of them made cargo "
                   "crossings and were dropped"))  # fmt: skip

    w = pd.read_csv(WAVES, parse_dates=["local_date"]).set_index("local_date").wave_height_m
    out.append(row("wave_height", "cargo", minutes, "minutes per 20 nm", estimate_with(cargo, w), used(cargo),
                   "Daily mean wave height at buoy 44099 added"))  # fmt: skip

    return out, describe(cargo, allx)


def describe(cargo: pd.DataFrame, allx: pd.DataFrame) -> dict:
    """Plain before-and-after numbers, with no model."""
    k = cargo[~cargo.near_switch]
    g = k.groupby("rule_on")
    desc = {
        str(on).lower(): {
            "crossings": int(len(v)),
            "days": int(v.local_date.nunique()),
            "inside_minutes_mean": float(v.in_elapsed_minutes_per_20nm.mean()),
            "outside_minutes_mean": float(v.out_elapsed_minutes_per_20nm.mean()),
            "gap_minutes_mean": float((v.in_elapsed_minutes_per_20nm - v.out_elapsed_minutes_per_20nm).mean()),
            "gap_minutes_median": float((v.in_elapsed_minutes_per_20nm - v.out_elapsed_minutes_per_20nm).median()),
            "inside_knots_median": float(v.in_avg_speed_time.median()),
            "outside_knots_median": float(v.out_avg_speed_time.median()),
            "inside_share_miles_over_10": float((v.in_share_nm_over_10 * 1).mean()),
        }
        for on, v in g
    }
    groups = allx[~allx.near_switch].groupby(["ship_group", "rule_on"]).size().unstack(fill_value=0)
    desc["crossings_by_group"] = {s: {str(c).lower(): int(n) for c, n in r.items()} for s, r in groups.iterrows()}
    return desc


ALL_COLS = (
    "analysis spec zone five_knot_rule name group outcome unit window effect low high cutoff days days_on "
    "detectable sd_day sd_noise crossings note"
).split()


def write_all(gold: Path) -> pd.DataFrame:
    """gold/effects_all.csv: the first window's estimates (as published) plus the season's, if written."""
    a = pd.read_csv(gold / "effects.csv").assign(analysis="first_window", spec="first_window", zone=ZONE,
                                                 five_knot_rule=False)  # fmt: skip
    parts = [a]
    if (gold / "season_effects.csv").exists():
        parts.append(pd.read_csv(gold / "season_effects.csv"))
    out = pd.concat(parts, ignore_index=True)[ALL_COLS]
    out.to_csv(gold / "effects_all.csv", index=False)
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    a = p.parse_args(argv)
    try:
        commit = crossings.design_commit()
    except crossings.SealError as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 3
    rows, desc = run(a.data)
    gold = a.data / "gold"
    gold.mkdir(parents=True, exist_ok=True)
    meta = {"zone": ZONE, "design_commit": commit, "created_utc": dt.datetime.now(dt.timezone.utc).isoformat()}
    (gold / "effects.json").write_text(json.dumps({**meta, "effects": rows, "descriptive": desc}, indent=2) + "\n")
    pd.DataFrame(rows).to_csv(gold / "effects.csv", index=False)
    write_all(gold)
    for r in rows:
        if r["effect"] is None:
            print(f"{r['name']:22s} {r['note']}")
        else:
            print(f"{r['name']:22s} {r['effect']:8.2f} [{r['low']:8.2f}, {r['high']:8.2f}] {r['unit']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

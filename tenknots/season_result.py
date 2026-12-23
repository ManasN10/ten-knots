"""The season analysis, as amended in DESIGN.md.

    python -m tenknots.season_result --gate     # rule-off rows only: noise numbers (docs/season_gate.md)
    python -m tenknots.season_result            # every result, after the amendment is committed and pushed

Input: data/silver_windows/<window>/, each window built in one run (tenknots.windows).

Left out of every season estimate: crossings within 6 hours of a switch, crawls (under 2 knots on average in
either band), crossings at a data edge, and days with an announced slow zone in the outside band. The main
specification also leaves out crossings under 5 knots in the outside band; every result is also reported
without that rule.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from tenknots import crossings, inference, slow_zones
from tenknots import estimate as first

ROOT = Path(__file__).resolve().parents[1]
WINDOWS_DIR = ROOT / "data" / "silver_windows"
CALENDAR = ROOT / "docs" / "results" / "slow_zone_calendar.csv"
OUTCOME = "elapsed_minutes_per_20nm"
OUTSIDE_SLOW_KNOTS = 5
EXTRA_PORTS = ["NYNJ", "DELB", "MORE"]
SPECS = {
    "main": ("off_switch",),
    "pooled": ("on_switch", "off_switch"),
    "on_switch": ("on_switch",),
    # The 2024 extension (DESIGN.md amendment): secondary only
    "april_may_2024": ("off_switch_2024",),
    "april_may_both_years": ("off_switch_2024", "off_switch"),
}


def available(spec: str) -> bool:
    return all(any((WINDOWS_DIR / w / "fct_zone_crossing").glob("zone_id=CHES/*.parquet")) for w in SPECS[spec])


def slow_days(zone: str) -> list:
    """Days left out for a slow zone in the outside band: the 2025-26 calendar, plus spring 2024."""
    c = pd.read_csv(CALENDAR, parse_dates=["local_date"])
    days = set(c[(c.zone_id == zone) & (c.status == "excluded")].local_date.dt.date)
    a, b = (pd.Timestamp(d).date() for d in inference.WINDOWS["off_switch_2024"])
    days |= set(slow_zones.excluded_days(zone, a, b, table=slow_zones.SLOW_2024).local_date)
    return sorted(days)


def load(windows, zone: str = "CHES", group: str | None = "cargo", rule_off_only: bool = True) -> pd.DataFrame:
    """Crossings for the windows. Rule-on rows only after the amendment is committed and pushed."""
    if not rule_off_only:
        crossings.amendment_commit()
    parts = []
    for w in windows:
        path = WINDOWS_DIR / w / "fct_zone_crossing" / f"zone_id={zone}"
        x = pd.read_parquet(path, filters=[("rule_on", "==", False)] if rule_off_only else None)
        a, b = (pd.Timestamp(d).date() for d in inference.WINDOWS[w])
        assert x.local_date.between(a, b).all(), f"{w}: a crossing dated outside the window"
        parts.append(x if group is None else x[x.ship_group == group])
    x = pd.concat(parts, ignore_index=True)
    if rule_off_only:
        assert not x.rule_on.any()
    return x


def outside_slow(x: pd.DataFrame) -> pd.Series:
    return 1200 / x[f"out_{OUTCOME}"] < OUTSIDE_SLOW_KNOTS


def position_jump(x: pd.DataFrame) -> pd.Series:
    """Over 60 knots in either band: a jump in the reported positions, not a real speed (dbt's range test)."""
    return (1200 / x[f"in_{OUTCOME}"] > 60) | (1200 / x[f"out_{OUTCOME}"] > 60)


def keep(x: pd.DataFrame, slow_rule: bool = True) -> pd.DataFrame:
    m = ~inference.slow_crawl(x) & ~x["at_data_edge"]
    if slow_rule:
        m &= ~outside_slow(x)
    return x[m]


def gates() -> dict:
    """Detectable effect for each specification, from rule-off rows only. Noise numbers only."""
    out = {}
    for spec, windows in SPECS.items():
        if not available(spec):
            continue
        x = load(windows)
        for slow_rule in (True, False):
            g = inference.gate(keep(x, slow_rule), windows=windows, exclude=slow_days("CHES"))
            out[f"{spec}{'' if slow_rule else '_without_5_knot_rule'}"] = {
                "windows": list(windows),
                "rule_off_crossings": int(len(keep(x, slow_rule))),
                **{k: float(g[k]) for k in ("detectable", "cutoff", "sd_day", "sd_noise", "rho_plan")},
            }
    return out


def branch(detectable: float) -> str:
    """DESIGN.md's decision rule, applied to the April-May number."""
    if detectable <= 12:
        return "continue"
    if detectable <= 20:
        return "continue, and add April and May 2024"
    return "description only"


def write_gate(g: dict) -> None:
    (ROOT / "docs" / "season_gate.json").write_text(json.dumps(g, indent=2) + "\n")
    names = {
        "main": "April-May alone (main)",
        "pooled": "Both windows pooled (secondary)",
        "on_switch": "October-November alone",
        "april_may_2024": "April-May 2024 alone (extension)",
        "april_may_both_years": "April-May 2024 and 2026 pooled (extension)",
    }
    lines = [
        "# Season gate: rule-off rows only",
        "",
        "Written by `python -m tenknots.season_result --gate`. Chesapeake cargo. Rule-off days only (October and "
        "May), read through a filter that never loads a rule-on row. Noise numbers only. The 2026 rows were "
        "recorded before the amendment; the 2024 rows before any 2024 rule-on row was read.",
        "",
        "| Specification | 5-knot outside rule | Rule-off crossings | Smallest detectable effect | Cutoff | "
        "Day swing sd | Crossing noise sd |",
        "|---|---|---|---|---|---|---|",
    ]
    for key, r in g.items():
        spec = key.replace("_without_5_knot_rule", "")
        lines.append(
            f"| {names[spec]} | {'no' if key.endswith('rule') else 'yes'} | {r['rule_off_crossings']} | "
            f"{r['detectable']:.1f} | {r['cutoff']:.2f} | {r['sd_day']:.1f} | {r['sd_noise']:.1f} |"
        )
    m = g["main"]["detectable"]
    lines += [
        "",
        f"**Decision rule (DESIGN.md), applied to April-May alone with the 5-knot rule:** {m:.1f} minutes, so "
        f"**{branch(m)}**.",
        "",
    ]
    (ROOT / "docs" / "season_gate.md").write_text("\n".join(lines))
    print("\n".join(lines))


SEASON_DIR = ROOT / "data" / "silver_season"
WAVES_HOURLY = [ROOT / "data_ref" / "waves_44099_hourly.csv"]
CONTAINERS = ROOT / "data" / "container_ships.csv"
OCT_1_11 = list(pd.date_range("2025-10-01", "2025-10-11").date)
WINTER = (dt.date(2025, 11, 28), dt.date(2026, 4, 30))
MIN = "minutes per 20 nm"
KN = "knots (slower is negative)"


def row(name, spec, zone, group, outcome, unit, r, n, slow_rule, note="") -> dict:
    out = first.row(name, group, outcome, unit, r, n, note)
    out.update({"analysis": "season", "spec": spec, "window": "+".join(SPECS[spec]), "zone": zone,
                "five_knot_rule": slow_rule})  # fmt: skip
    return out


def est(x, spec, **kw):
    return inference.estimate(x, windows=SPECS[spec], **kw)


def government_mmsi(windows) -> set[int]:
    z = pd.read_csv(crossings.ZONES).set_index("zone_id").loc["CHES"]
    files = []
    for w in windows:
        a, b = (pd.Timestamp(d) for d in inference.WINDOWS[w])
        files += [ROOT / "data" / "bronze" / f"date={d.date()}" / "part-0.parquet" for d in pd.date_range(a, b)]
    names = ", ".join(f"'{f.as_posix()}'" for f in files if f.exists())
    q = f"""SELECT DISTINCT mmsi FROM read_parquet([{names}])
            WHERE vessel_type IN {first.GOV_CODES} AND latitude BETWEEN {z.lat0 - 1.5} AND {z.lat0 + 1.5}
              AND longitude BETWEEN {z.lon0 - 2} AND {z.lon0 + 2}"""
    return {int(r[0]) for r in duckdb.sql(q).fetchall()}


def daily_waves() -> pd.Series | None:
    parts = [pd.read_csv(f) for f in WAVES_HOURLY if f.exists()]
    if not parts:
        return None
    h = pd.concat(parts)
    h["local_date"] = (
        pd.to_datetime(h.hour_utc)
        .dt.tz_localize("UTC")
        .dt.tz_convert("America/New_York")
        .dt.tz_localize(None)
        .dt.normalize()
    )
    return h.groupby("local_date").wave_height_m.mean()


def main_results() -> list[dict]:
    out = []
    for slow_rule in (True, False):
        for spec, windows in SPECS.items():
            if not available(spec):
                continue
            x = keep(load(windows, rule_off_only=False), slow_rule)
            ex = slow_days("CHES")
            out.append(row("estimate", spec, "CHES", "cargo", OUTCOME, MIN, est(x, spec, exclude=ex),
                           first.used(x, ex), slow_rule))  # fmt: skip
            if "on_switch" in windows:
                ex2 = ex + OCT_1_11
                out.append(row("window_starts_oct_12", spec, "CHES", "cargo", OUTCOME, MIN,
                               est(x, spec, exclude=ex2), first.used(x, ex2), slow_rule,
                               "October 1 to 11 not confirmed free of slow zones"))  # fmt: skip
        for zone in EXTRA_PORTS:
            x = keep(load(("off_switch",), zone=zone, rule_off_only=False), slow_rule)
            ex = slow_days(zone)
            out.append(row("other_port", "main", zone, "cargo", OUTCOME, MIN, est(x, "main", exclude=ex),
                           first.used(x, ex), slow_rule, f"{len([d for d in ex if d.month in (4, 5)])} "
                           "slow-zone days left out"))  # fmt: skip
            jump = position_jump(x)
            if slow_rule and jump.any():
                out.append(row("other_port_no_position_jumps", "main", zone, "cargo", OUTCOME, MIN,
                               est(x[~jump], "main", exclude=ex), first.used(x[~jump], ex), slow_rule,
                               f"check, not in the design: {int(jump.sum())} crossing(s) over 60 knots in a band "
                               "(a position jump) left out"))  # fmt: skip
    return out


def secondary_results() -> list[dict]:
    out, ex = [], slow_days("CHES")
    waves = daily_waves()
    cont = set(pd.read_csv(CONTAINERS).mmsi) if CONTAINERS.exists() else None
    for spec in ("main", "on_switch"):
        w = SPECS[spec]
        allx = keep(load(w, group=None, rule_off_only=False))
        cargo = allx[allx.ship_group == "cargo"]
        n = first.used(cargo, ex)
        out.append(row("knots", spec, "CHES", "cargo", "avg_speed_time", KN,
                       est(cargo, spec, exclude=ex, outcome="avg_speed_time"), n, True))  # fmt: skip
        logx = cargo.copy()
        for side in ("in_", "out_"):
            logx[side + OUTCOME] = np.log(logx[side + OUTCOME])
        r = est(logx, spec, exclude=ex)
        r = {**r, **{k: 100 * (np.exp(r[k]) - 1) for k in ("effect", "low", "high", "detectable")}}
        out.append(row("log_minutes", spec, "CHES", "cargo", "log " + OUTCOME, "percent", r, n, True))
        out.append(row("no_seasonal_slope", spec, "CHES", "cargo", OUTCOME, MIN,
                       est(cargo, spec, exclude=ex, trend=False), n, True))  # fmt: skip
        inside = cargo.copy()
        inside["out_" + OUTCOME] = 0.0
        out.append(row("inside_only", spec, "CHES", "cargo", "in_" + OUTCOME, MIN, est(inside, spec, exclude=ex),
                       n, True, "Outside column set to a constant"))  # fmt: skip
        tank = allx[allx.ship_group == "tanker"]
        out.append(row("tankers", spec, "CHES", "tanker", OUTCOME, MIN, est(tank, spec, exclude=ex),
                       first.used(tank, ex), True))  # fmt: skip
        tug = allx[allx.ship_group == "tug"]
        out.append(row("tugs_knots", spec, "CHES", "tug", "avg_speed_time", KN,
                       est(tug, spec, exclude=ex, outcome="avg_speed_time"), first.used(tug, ex), True))  # fmt: skip
        gov = government_mmsi(w)
        nogov = cargo[~cargo.mmsi.isin(gov)]
        out.append(row("no_government_codes", spec, "CHES", "cargo", OUTCOME, MIN, est(nogov, spec, exclude=ex),
                       first.used(nogov, ex), True, f"{len(gov)} ships reported code 35 or 55 nearby"))  # fmt: skip
        if waves is not None:
            d = inference.daily_series(cargo, windows=w, exclude=ex)
            if d.index.isin(waves.dropna().index).mean() > 0.9:
                out.append(row("wave_height", spec, "CHES", "cargo", OUTCOME, MIN,
                               first.estimate_with(cargo, waves, windows=w, exclude=ex), n, True,
                               "Daily mean wave height at buoy 44099 added"))  # fmt: skip
        wide_dir = ROOT / "data" / "silver_windows_wide_gap"
        if all((wide_dir / v / "fct_zone_crossing" / "zone_id=CHES").exists() for v in w):
            global WINDOWS_DIR
            saved, WINDOWS_DIR = WINDOWS_DIR, wide_dir
            try:
                wide = keep(load(w, rule_off_only=False))
            finally:
                WINDOWS_DIR = saved
            note = "Inside 5-15, outside 25-35, at least 6 miles each"
            out.append(row("wide_gap", spec, "CHES", "cargo", OUTCOME, MIN, est(wide, spec, exclude=ex),
                           first.used(wide, ex), True, note))  # fmt: skip
        if cont is not None:
            c = cargo[cargo.mmsi.isin(cont)]
            note = "Container ships inferred from where they dock (docs/containers.md)"
            out.append(row("container_ships", spec, "CHES", "cargo", OUTCOME, MIN, est(c, spec, exclude=ex),
                           first.used(c, ex), True, note))  # fmt: skip
            r = est(c, spec, exclude=ex, outcome="avg_speed_time")
            out.append(row("container_ships_knots", spec, "CHES", "cargo", "avg_speed_time", KN, r,
                           first.used(c, ex), True, note))  # fmt: skip
    return out


def switch_check() -> list[dict]:
    """Does the share of crossings under 5 knots outside change at the switch? Percentage points, same model."""
    out = []
    for spec in ("main", "on_switch"):
        x = keep(load(SPECS[spec], rule_off_only=False), slow_rule=False)
        y = x.copy()
        y["in_" + OUTCOME] = outside_slow(x).astype(float) * 100
        y["out_" + OUTCOME] = 0.0
        ex = slow_days("CHES")
        k = x[~x.near_switch]
        share = outside_slow(k).groupby(k.rule_on).mean()
        note = (f"Share under 5 knots outside: {share.get(False, np.nan):.1%} with the rule off, "
                f"{share.get(True, np.nan):.1%} with it on")  # fmt: skip
        out.append(row("switch_check_under_5_knots_outside", spec, "CHES", "cargo", "share under 5 knots outside",
                       "percentage points", est(y, spec, exclude=ex), first.used(x, ex), False, note))  # fmt: skip
    return out


def season_crossings(zone: str = "CHES") -> pd.DataFrame:
    x = pd.concat(
        [pd.read_parquet(f) for f in sorted(SEASON_DIR.glob(f"*/fct_zone_crossing/zone_id={zone}/*.parquet"))]
    )
    return x[x.ship_group == "cargo"]


def fake_switches(real: dict) -> tuple[pd.DataFrame, dict]:
    """April-May's shape (30 days on, then 31 off) placed across the winter, when the rule never changes."""
    crossings.amendment_commit()
    x = season_crossings()
    x = keep(x[pd.to_datetime(x.local_date).dt.date.between(*WINTER)])
    cal = pd.read_csv(CALENDAR, parse_dates=["local_date"])
    skip = cal[(cal.zone_id == "CHES") & (cal.status != "clean")].local_date.dt.date.tolist()
    rows = []
    for s in pd.date_range(WINTER[0] + dt.timedelta(days=30), WINTER[1] - dt.timedelta(days=30)):
        a, b = s - pd.Timedelta(days=30), s + pd.Timedelta(days=30)
        inference.WINDOWS["fake"] = (str(a.date()), str(b.date()))
        y = x[pd.to_datetime(x.local_date).between(a, b)].copy()
        y["rule_on"] = (pd.to_datetime(y.local_date) < s).to_numpy()
        try:
            r = inference.estimate(y, windows=("fake",), exclude=skip)
        except (ValueError, np.linalg.LinAlgError):
            continue
        if r["days_on"] >= 10 and r["days"] - r["days_on"] >= 10:
            rows.append(
                {"fake_switch_off": s.date(), **{k: r[k] for k in ("effect", "low", "high", "days", "days_on")}}
            )
    inference.WINDOWS.pop("fake", None)
    f = pd.DataFrame(rows)
    summary = {
        "fakes": int(len(f)),
        "effect_min": float(f.effect.min()),
        "effect_max": float(f.effect.max()),
        "effect_sd": float(f.effect.std()),
        "share_left_out_zero": float(((f.low > 0) | (f.high < 0)).mean()),
        "share_at_least_as_large_as_real": float((f.effect.abs() >= abs(real["effect"])).mean()),
    }
    return f, summary


def descriptive() -> dict:
    crossings.amendment_commit()
    out = {}
    for spec in ("main", "on_switch"):
        x = keep(load(SPECS[spec], rule_off_only=False))
        out[spec] = first.describe(x[x.ship_group == "cargo"], x)
    x = season_crossings()
    x = keep(x[~x.near_switch])
    days = x.assign(gap=x["in_" + OUTCOME] - x["out_" + OUTCOME]).groupby(["local_date", "rule_on"]).gap.mean()
    days = days.reset_index()
    on, off = days[days.rule_on].gap.mean(), days[~days.rule_on].gap.mean()
    out["whole_season_on_minus_off"] = {
        "days_on": int(days.rule_on.sum()),
        "days_off": int((~days.rule_on).sum()),
        "gap_on": float(on),
        "gap_off": float(off),
        "difference": float(on - off),
    }
    h = pd.concat([pd.read_parquet(f) for f in sorted(SEASON_DIR.glob("*/speed_histogram/zone_id=CHES/*.parquet"))])
    h = h[(h.ship_group == "cargo") & (h.band == "inside")]
    share = h.assign(fast=h.speed_bin >= 10).groupby(["rule_on", "fast"]).miles.sum().unstack()
    out["inside_share_miles_under_10_knots"] = {str(k).lower(): float(r[False] / r.sum()) for k, r in share.iterrows()}
    return out


def main_window() -> dict:
    """What the main estimate (April-May 2026, Chesapeake cargo) used and left out, day by day and crossing by
    crossing, written to data/gold/season_main_window.json for the README."""
    x = load(SPECS["main"], rule_off_only=False)
    a, b = (pd.Timestamp(d) for d in inference.WINDOWS["off_switch"])
    all_days = pd.date_range(a, b)
    slow = [d for d in slow_days("CHES") if a.date() <= d <= b.date()]
    k = keep(x, True)
    used = k[~k.near_switch & ~pd.to_datetime(k.local_date).isin(pd.to_datetime(slow))]
    per_day = used.groupby(pd.to_datetime(used.local_date)).size().reindex(all_days, fill_value=0)
    thin = per_day[(per_day < 3) & ~per_day.index.isin(pd.to_datetime(slow))]
    switch = pd.Timestamp("2026-05-01 04:00", tz="UTC")
    near = k[k.near_switch]
    return {
        "window": [str(a.date()), str(b.date())],
        "days_in_window": len(all_days),
        "days_left_out": len(slow) + len(thin),
        "slow_zone_days_left_out": len(slow),
        "days_under_3_crossings": [str(d.date()) for d in thin.index],
        "days_used": int(len(all_days) - len(slow) - len(thin)),
        "switch_utc": str(switch),
        "crossings_cargo": int(len(x)),
        "left_out_at_data_edge": int(x.at_data_edge.sum()),
        "left_out_crawl": int((inference.slow_crawl(x) & ~x.at_data_edge).sum()),
        "left_out_under_5_knots_outside": int(
            len(x) - len(k) - x.at_data_edge.sum() - (inference.slow_crawl(x) & ~x.at_data_edge).sum()
        ),  # fmt: skip
        "left_out_within_6_hours_of_switch": int(len(near)),
        "crossings_used": int(len(used)),
        "extension_2024": extension_days(),
    }


def extension_days() -> dict:
    """The April-May 2024 window: which days spring 2024 slow zones took out, as runs of dates."""
    a, b = (pd.Timestamp(d).date() for d in inference.WINDOWS["off_switch_2024"])
    slow = [d for d in slow_days("CHES") if a <= d <= b]
    runs, start = [], None
    for i, d in enumerate(slow):
        start = start or d
        if i + 1 == len(slow) or (slow[i + 1] - d).days > 1:
            runs.append([str(start), str(d)])
            start = None
    return {"days_in_window": (b - a).days + 1, "slow_zone_days_left_out": len(slow), "slow_zone_runs": runs}


def run_all() -> dict:
    commit = crossings.amendment_commit()
    rows = main_results() + secondary_results() + switch_check()
    real = next(r for r in rows if r["name"] == "estimate" and r["spec"] == "main" and r["five_knot_rule"])
    fakes, fake_summary = (pd.DataFrame(), {}) if real["effect"] is None else fake_switches(real)
    gold = ROOT / "data" / "gold"
    gold.mkdir(parents=True, exist_ok=True)
    meta = {"amendment_commit": commit, "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    res = {**meta, "effects": rows, "fake_switches": fake_summary, "descriptive": descriptive()}
    (gold / "season_main_window.json").write_text(json.dumps(main_window(), indent=2) + "\n")
    (gold / "season_effects.json").write_text(json.dumps(res, indent=2, default=str) + "\n")
    pd.DataFrame(rows).to_csv(gold / "season_effects.csv", index=False)
    first.write_all(gold)
    if len(fakes):
        fakes.to_csv(gold / "season_fake_switches.csv", index=False)
    for r in rows:
        tag = f"{r['name']}/{r['spec']}/{r['zone']}/{r['group']}/{'5kn' if r['five_knot_rule'] else 'all'}"
        if r["effect"] is None:
            print(f"{tag:58s} {r['note']}")
        else:
            print(f"{tag:58s} {r['effect']:8.2f} [{r['low']:8.2f}, {r['high']:8.2f}] {r['unit']}")
    print("fake switches:", fake_summary)
    return res


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--gate", action="store_true", help="rule-off noise numbers only")
    p.add_argument("--main-window", action="store_true", help="only what the main estimate used and left out")
    a = p.parse_args(argv)
    if a.main_window:
        out = ROOT / "data" / "gold" / "season_main_window.json"
        out.write_text(json.dumps(main_window(), indent=2) + "\n")
        print(out.read_text())
        return 0
    if a.gate:
        write_gate(gates())
        return 0
    run_all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

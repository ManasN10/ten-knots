"""Charts for the season result (DESIGN.md amendment).

    python -m tenknots.season_charts

Reads data/silver_windows/off_switch/ and data/gold/season_effects.json; writes docs/img/season_*.{svg,png}
and data/gold/season_charts.json (every number shown in a chart title).
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from tenknots import inference, season_result  # noqa: E402
from tenknots.charts import ACCENT, EXPECTED_2017, GREY, INK, save  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OFF = ROOT / "data" / "silver_windows" / "off_switch"
OUT = ROOT / "docs" / "img"
LABEL = {True: "April, rule on", False: "May, rule off"}


def _table(name: str) -> pd.DataFrame:
    t = pd.read_parquet(OFF / name / "zone_id=CHES")
    return t[t.ship_group == "cargo"]


def speed_spread() -> dict:
    h = _table("speed_histogram")
    h = h[h.band == "inside"]
    share = h.groupby(["rule_on", "speed_bin"]).miles.sum().unstack(0, fill_value=0)
    share = share / share.sum()
    over = {on: float(share.loc[share.index >= 10, on].sum()) for on in share.columns}
    fig, ax = plt.subplots(figsize=(7.5, 4))
    x = share.index.to_numpy(float) + 0.125
    ax.fill_between(x, share[False] * 100, step="mid", color=GREY, alpha=0.6, lw=0)
    ax.step(x, share[True] * 100, where="mid", color=ACCENT, lw=1.8)
    ax.axvline(10, color=INK, lw=0.8, ls="--")
    ax.text(10.1, 0.02, "10 knots", transform=ax.get_xaxis_transform(), fontsize=9)
    lx = min(float(share.index.max()), float(share[False].idxmax()) + 4)
    ax.text(lx, float(share[False].loc[share.index >= lx].iloc[0]) * 100 + 1.0, LABEL[False], color="#4b5563")
    ax.annotate(LABEL[True], (float(share[True].idxmax()) + 0.125, share[True].max() * 100), xytext=(-10, -4),
                ha="right", textcoords="offset points", color=ACCENT)  # fmt: skip
    ax.set_xlim(0, 20)
    ax.set_xlabel("speed over ground, knots")
    ax.set_ylabel("share of miles sailed, %")
    ax.set_title(f"Cargo miles above 10 knots inside the zone: {over[True]:.0%} in April, {over[False]:.0%} in May")
    save(fig, OUT, "season_speed_spread")
    return {"share_over_10_on": over[True], "share_over_10_off": over[False]}


def speed_distance() -> dict:
    p = _table("speed_profile").groupby(["rule_on", "distance_bin"])[["miles", "minutes"]].sum()
    speed = (60 * p.miles / p.minutes).unstack(0)
    fig, ax = plt.subplots(figsize=(7.5, 4))
    for lo, hi in [(5, 18), (22, 35)]:
        ax.axvspan(lo, hi, color="#f3f4f6", lw=0)
    ax.text(11.5, 0.5, "inside band", ha="center", color="#6b7280", fontsize=8)
    ax.text(28.5, 0.5, "outside band", ha="center", color="#6b7280", fontsize=8)
    ax.axvline(20, color=INK, lw=0.8, ls="--")
    ax.text(20.2, 1.6, "zone edge, 20 miles", fontsize=8)
    ax.axhline(10, color=GREY, lw=0.8)
    x = speed.index.to_numpy(float) - 0.5
    ends = {on: float(speed[on].dropna().iloc[-1]) for on in speed.columns}
    if abs(ends[True] - ends[False]) < 0.8:
        mid, up = (ends[True] + ends[False]) / 2, 1 if ends[True] >= ends[False] else -1
        ends = {True: mid + 0.4 * up, False: mid - 0.4 * up}
    for on, color in [(False, "#6b7280"), (True, ACCENT)]:
        ax.plot(x, speed[on], color=color, lw=1.8)
        ax.text(x[-1] + 0.3, ends[on], LABEL[on], va="center", color=color, fontsize=9)
    inside = {
        on: float(60 * p.loc[on].loc[6:18].miles.sum() / p.loc[on].loc[6:18].minutes.sum()) for on in (True, False)
    }
    ax.set_xlim(0, 41)
    ax.set_ylim(0, max(16, float(np.nanmax(speed.to_numpy())) + 1))
    ax.set_xlabel("miles from the entrance")
    ax.set_ylabel("average speed, knots")
    ax.set_title(
        f"Cargo ships averaged {inside[True]:.1f} knots in the inside band in April and {inside[False]:.1f} in May"
    )
    save(fig, OUT, "season_speed_distance")
    return {"inside_knots_on": inside[True], "inside_knots_off": inside[False]}


def day_by_day() -> dict:
    x = season_result.keep(season_result.load(("off_switch",), rule_off_only=False))
    d = inference.daily_series(x, windows=("off_switch",), exclude=season_result.slow_days("CHES"))
    X = inference.design(d.index, d["rule_on"], d["window"], True)
    beta, *_ = np.linalg.lstsq(X, d["mean"].to_numpy(float), rcond=None)
    on = d["rule_on"].to_numpy(bool)
    fig, ax = plt.subplots(figsize=(7.5, 4))
    ax.axhline(0, color=GREY, lw=0.8)
    ax.bar(d.index[~on], d["mean"][~on], color=GREY, width=0.8)
    ax.bar(d.index[on], d["mean"][on], color=ACCENT, width=0.8)
    ax.plot(d.index, X @ beta, color=INK, lw=1)
    ax.axvline(pd.Timestamp("2026-04-30 12:00"), color=INK, lw=0.8, ls="--")
    ax.text(pd.Timestamp("2026-05-01"), ax.get_ylim()[1] * 0.92, " rule off", fontsize=9)
    ax.set_ylabel("inside minus outside, minutes per 20 miles")
    a, b = float(d["mean"][on].mean()), float(d["mean"][~on].mean())
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b %-d"))
    ax.set_title(f"Daily cargo gap averaged {a:.0f} minutes in April, with the rule on, and {b:.0f} in May")
    fig.autofmt_xdate()
    save(fig, OUT, "season_day_by_day")
    return {"daily_gap_on": a, "daily_gap_off": b, "days": int(len(d))}


NAMES = {
    ("estimate", "main", "CHES", True): "Spring 2026 (main)",
    ("estimate", "main", "CHES", False): "Spring 2026, without the 5-knot rule",
    ("estimate", "pooled", "CHES", True): "Fall 2025 and spring 2026, pooled",
    ("estimate", "on_switch", "CHES", True): "Fall 2025, with the season's rules",
    ("estimate", "april_may_2024", "CHES", True): "Spring 2024 alone",
    ("estimate", "april_may_both_years", "CHES", True): "Spring 2024 and spring 2026, pooled",
    ("other_port", "main", "NYNJ", True): "New York, spring 2026",
    ("other_port", "main", "DELB", True): "Delaware Bay, spring 2026",
    ("container_ships", "main", "CHES", True): "Container ships, spring 2026 (exploratory)",
}


def all_results(first_window: dict) -> dict:
    e = json.loads((ROOT / "data" / "gold" / "season_effects.json").read_text())["effects"]
    rows = [(NAMES[k], r) for r in e if (k := (r["name"], r["spec"], r["zone"], r["five_knot_rule"])) in NAMES]
    rows = [(n, r) for n, r in rows if r["effect"] is not None]
    rows.insert(4, ("Fall 2025, as first published", first_window))
    rows = rows[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 1.4 + 0.42 * len(rows)))
    y = np.arange(len(rows))
    ax.axvline(0, color=GREY, lw=0.8)
    ax.axvline(EXPECTED_2017, color="#b45309", lw=0.8, ls=":")
    colors = [ACCENT if n.endswith("(main)") else INK for n, _ in rows]
    ax.hlines(y, [r["low"] for _, r in rows], [r["high"] for _, r in rows], color=colors, lw=2)
    ax.scatter([r["effect"] for _, r in rows], y, color=colors, zorder=3, s=18)
    ax.set_yticks(y, [n for n, _ in rows])
    ax.set_xlabel("extra minutes per 20 miles with the rule on\n(dotted line: 2017 study, about 33)")
    main = next(r for n, r in rows if n.endswith("(main)"))
    ax.set_title(f"Every main estimate, with its interval\nMain: {main['effect']:.0f} minutes "
                 f"({main['low']:.0f} to {main['high']:.0f})", loc="left")  # fmt: skip
    save(fig, OUT, "season_all_results")
    return {
        "estimates_shown": len(rows),
        "main_effect": main["effect"],
        "main_low": main["low"],
        "main_high": main["high"],
    }


def fake_switches() -> dict:
    f = pd.read_csv(ROOT / "data" / "gold" / "season_fake_switches.csv")
    e = json.loads((ROOT / "data" / "gold" / "season_effects.json").read_text())
    real = next(r for r in e["effects"] if r["name"] == "estimate" and r["spec"] == "main" and r["five_knot_rule"])
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    ax.hist(f.effect, bins=np.arange(np.floor(f.effect.min()) - 1, np.ceil(f.effect.max()) + 2, 1.0), color=GREY,
            rwidth=0.9)  # fmt: skip
    ax.axvline(real["effect"], color=ACCENT, lw=1.8)
    ax.text(real["effect"], ax.get_ylim()[1] * 0.9, f"  real switch: {real['effect']:.1f}", color=ACCENT, fontsize=9)
    ax.set_xlabel("estimate, minutes per 20 miles")
    ax.set_ylabel("fake switches")
    s = e["fake_switches"]
    ax.set_title(f"{s['fakes']} fake switches in winter, when the rule never changes: "
                 f"{s['share_at_least_as_large_as_real']:.0%} as large as the real one")  # fmt: skip
    save(fig, OUT, "season_fake_switches")
    return s


def main() -> int:
    first = next(r for r in json.loads((ROOT / "docs" / "results" / "effects.json").read_text())["effects"]
                 if r["name"] == "main")  # fmt: skip
    out = {
        "speed_spread": speed_spread(),
        "speed_distance": speed_distance(),
        "day_by_day": day_by_day(),
        "all_results": all_results(first),
        "fake_switches": fake_switches(),
    }
    (ROOT / "data" / "gold" / "season_charts.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

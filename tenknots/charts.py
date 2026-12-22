"""The four charts, as SVG and PNG in docs/img/. Titles are written from the numbers they show.

    python -m tenknots.charts [--data data]

1. speed_spread    miles sailed at each speed by cargo ships inside the zone, before and after November 1
2. speed_distance  cargo speed at each mile from the entrance, rule off and on
3. day_by_day      the daily inside-minus-outside gap, with the switch and the model's fit
4. all_results     every estimate in effects.json with its interval
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from tenknots import crossings, inference  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ZONE = "CHES"
ACCENT, GREY, INK = "#1d4ed8", "#9ca3af", "#111827"
EXPECTED_2017 = 33.0

plt.rcParams.update(
    {
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlelocation": "left",
        "axes.titlesize": 11,
        "axes.edgecolor": "#6b7280",
        "svg.fonttype": "none",
    }
)


def save(fig, out: Path, name: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    for ext in ("svg", "png"):
        fig.savefig(out / f"{name}.{ext}", dpi=150)
    plt.close(fig)


def _silver(data: Path, table: str) -> pd.DataFrame:
    return pd.read_parquet(crossings.silver_dir(data) / table / f"zone_id={ZONE}")


def speed_spread(data: Path, out: Path) -> dict:
    h = _silver(data, "speed_histogram")
    h = h[(h.ship_group == "cargo") & (h.band == "inside")]
    t = h.groupby(["rule_on", "speed_bin"]).miles.sum().unstack(0, fill_value=0)
    share = t / t.sum()
    over = {on: float(share.loc[share.index >= 10, on].sum()) for on in share.columns}
    fig, ax = plt.subplots(figsize=(7.5, 4))
    x = share.index.to_numpy(float) + 0.125
    ax.fill_between(x, share.get(False, 0) * 100, step="mid", color=GREY, alpha=0.6, lw=0)
    ax.step(x, share.get(True, 0) * 100, where="mid", color=ACCENT, lw=1.8)
    ax.axvline(10, color=INK, lw=0.8, ls="--")
    ax.text(10.1, 0.02, "10 knots", transform=ax.get_xaxis_transform(), fontsize=9)
    peak_on = share[True].idxmax() if True in share else 0
    if False in share:  # label the grey bars a few knots above their peak, clear of the 10-knot line
        lx = min(float(share.index.max()), float(share[False].idxmax()) + 4)
        ly = float(share[False].loc[share.index >= lx].iloc[0]) * 100
        ax.text(lx, ly + 1.0, "before Nov 1", color="#4b5563")
    ax.annotate("Nov 1 to 8", (peak_on + 0.125, share[True].max() * 100), xytext=(-10, -4), ha="right",
                textcoords="offset points", color=ACCENT)  # fmt: skip
    ax.set_xlim(0, 20)
    ax.set_xlabel("speed over ground, knots")
    ax.set_ylabel("share of miles sailed, %")
    ax.set_title(
        f"Cargo miles sailed above 10 knots inside the zone: {over.get(False, 0):.0%} before November 1, "
        f"{over.get(True, 0):.0%} after"
    )
    save(fig, out, "speed_spread")
    return {"share_over_10_off": over.get(False), "share_over_10_on": over.get(True)}


def speed_distance(data: Path, out: Path) -> dict:
    p = _silver(data, "speed_profile")
    p = p[p.ship_group == "cargo"].groupby(["rule_on", "distance_bin"])[["miles", "minutes"]].sum()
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
    if len(ends) == 2 and abs(ends[True] - ends[False]) < 0.8:  # keep the two end labels apart
        mid, up = (ends[True] + ends[False]) / 2, 1 if ends[True] >= ends[False] else -1
        ends = {True: mid + 0.4 * up, False: mid - 0.4 * up}
    for on, color, label in [(False, "#6b7280", "before Nov 1"), (True, ACCENT, "Nov 1 to 8")]:
        if on in speed:
            ax.plot(x, speed[on], color=color, lw=1.8)
            ax.text(x[-1] + 0.3, ends[on], label, va="center", color=color, fontsize=9)
    inside = {on: float(60 * p.loc[on].loc[6:18].miles.sum() / p.loc[on].loc[6:18].minutes.sum())
              for on in speed.columns}  # fmt: skip
    ax.set_xlim(0, 39)
    ax.set_ylim(0, max(16, float(np.nanmax(speed.to_numpy())) + 1))
    ax.set_xlabel("miles from the entrance")
    ax.set_ylabel("average speed, knots")
    ax.set_title(
        f"Cargo ships averaged {inside.get(False, float('nan')):.1f} knots in the inside band before November 1 "
        f"and {inside.get(True, float('nan')):.1f} after"
    )
    save(fig, out, "speed_distance")
    return {"inside_knots_off": inside.get(False), "inside_knots_on": inside.get(True)}


def day_by_day(data: Path, out: Path) -> dict:
    x = pd.read_parquet(crossings.silver_dir(data) / "fct_zone_crossing" / f"zone_id={ZONE}")
    x = x[x.ship_group == "cargo"]
    d = inference.daily_series(x)
    X = inference.design(d.index, d["rule_on"], d["window"], True)
    beta, *_ = np.linalg.lstsq(X, d["mean"].to_numpy(float), rcond=None)
    fit = X @ beta
    fig, ax = plt.subplots(figsize=(7.5, 4))
    on = d["rule_on"].to_numpy(bool)
    ax.axhline(0, color=GREY, lw=0.8)
    ax.bar(d.index[~on], d["mean"][~on], color=GREY, width=0.8)
    ax.bar(d.index[on], d["mean"][on], color=ACCENT, width=0.8)
    ax.plot(d.index, fit, color=INK, lw=1)
    ax.axvline(pd.Timestamp("2025-10-31 12:00"), color=INK, lw=0.8, ls="--")
    ax.text(pd.Timestamp("2025-11-01"), ax.get_ylim()[1] * 0.92, " rule on", fontsize=9)
    ax.set_ylabel("inside minus outside, minutes per 20 miles")
    before, after = float(d["mean"][~on].mean()), float(d["mean"][on].mean()) if on.any() else float("nan")
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b %-d"))
    ax.set_title(f"Daily cargo gap averaged {before:.0f} minutes before November 1 and {after:.0f} after")
    fig.autofmt_xdate()
    save(fig, out, "day_by_day")
    return {"daily_gap_off": before, "daily_gap_on": after, "days": int(len(d))}


def all_results(data: Path, out: Path) -> dict:
    e = pd.DataFrame(json.loads((data / "gold" / "effects.json").read_text())["effects"])
    skipped = e[e.effect.isna()].name.tolist()
    e = e[e.effect.notna()].astype({"effect": float, "low": float, "high": float})
    units = list(dict.fromkeys(e.unit))
    fig, axes = plt.subplots(len(units), 1, figsize=(7.5, 1.2 + 0.42 * len(e)), squeeze=False,
                             gridspec_kw={"height_ratios": [max(1, (e.unit == u).sum()) for u in units]})  # fmt: skip
    for ax, unit in zip(axes[:, 0], units):
        k = e[e.unit == unit].iloc[::-1]
        y = np.arange(len(k))
        ax.axvline(0, color=GREY, lw=0.8)
        if unit.startswith("minutes"):
            ax.axvline(EXPECTED_2017, color="#b45309", lw=0.8, ls=":")

        colors = [ACCENT if n == "main" else INK for n in k.name]
        ax.hlines(y, k.low, k.high, color=colors, lw=2)
        ax.scatter(k.effect, y, color=colors, zorder=3, s=18)
        ax.set_yticks(y, [n.replace("_", " ") for n in k.name])
        ax.set_xlabel(unit + ("   (dotted: 2017 study, about 33)" if unit.startswith("minutes") else ""))
    main = e.set_index("name").loc["main"]
    axes[0, 0].set_title(
        f"Every estimate, with its interval. Main: {main.effect:.0f} minutes per 20 miles "
        f"({main.low:.0f} to {main.high:.0f})"
    )
    if skipped:
        fig.text(0.01, 0.005, "Not estimable, so not shown: " + ", ".join(s.replace("_", " ") for s in skipped),
                 fontsize=8, color="#6b7280")  # fmt: skip
    save(fig, out, "all_results")
    return {"estimates": int(len(e)), "not_estimable": skipped}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--out", type=Path, default=ROOT / "docs" / "img")
    a = p.parse_args(argv)
    summary = {}
    for f in (speed_spread, speed_distance, day_by_day, all_results):
        summary[f.__name__] = f(a.data, a.out)
    (a.data / "gold").mkdir(parents=True, exist_ok=True)
    (a.data / "gold" / "charts.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

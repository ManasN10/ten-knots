"""Gate 2: can October alone detect an effect of the expected size? Rule-off rows only.

    python -m tenknots.gate2 [--compare data/silver_run1]

1. gate() on October cargo crossings: detectable effect, cutoff and noise.
2. Fake switches: for each day from October 9 to 24, pretend the rule ran for 8 days from that day,
   using October rows only, and estimate. A check for obvious trouble, not a test: the windows overlap.
3. With --compare, check that a rerun of the crossing job gave identical rows.

Writes docs/gate2.md, docs/gate2.json and docs/img/fake_switches.{png,svg}.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from tenknots import inference  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OCT = (dt.date(2025, 10, 1), dt.date(2025, 10, 31))
ACCENT, GREY = "#1d4ed8", "#6b7280"


def october_cargo(data: Path, zone: str = "CHES") -> pd.DataFrame:
    x = pd.read_parquet(
        data / "silver" / "fct_zone_crossing" / f"zone_id={zone}",
        filters=[("rule_on", "==", False), ("local_date", ">=", OCT[0]), ("local_date", "<=", OCT[1])],
    )
    x = x[x.ship_group == "cargo"].copy()
    assert not x.rule_on.any()
    return x


def fake_switches(x: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for start in pd.date_range("2025-10-09", "2025-10-24"):
        y = x.copy()
        d = pd.to_datetime(y.local_date)
        y["rule_on"] = ((d >= start) & (d < start + dt.timedelta(days=8))).to_numpy()
        r = inference.estimate(y, windows=("on_switch",))
        rows.append({"fake_start": start.date(), **{k: r[k] for k in ["effect", "low", "high", "days", "days_on"]}})
    return pd.DataFrame(rows)


def plot(fake: pd.DataFrame, detectable: float, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.axhline(0, color=GREY, lw=0.8)
    ax.vlines(fake.fake_start, fake.low, fake.high, color=ACCENT, alpha=0.35, lw=3)
    ax.plot(fake.fake_start, fake.effect, "o", color=ACCENT, ms=4)
    for sign in (1, -1):
        ax.axhline(sign * detectable, color=GREY, lw=0.8, ls="--")
    ax.text(
        fake.fake_start.iloc[-1], detectable, " smallest detectable", va="bottom", ha="right", color=GREY, fontsize=8
    )
    ax.set_ylabel("minutes per 20 miles")
    ax.set_title("With no rule in October, fake 8-day switches find nothing systematic", fontsize=10, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.autofmt_xdate()
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(out.with_suffix(f".{ext}"), dpi=130)
    plt.close(fig)


def compare_runs(a: Path, b: Path) -> dict:
    out = {}
    for name in ["fct_zone_crossing", "speed_histogram", "speed_profile"]:
        x, y = pd.read_parquet(a / name), pd.read_parquet(b / name)
        cols = sorted(x.columns)
        x = x[cols].sort_values(cols[:6] if name == "fct_zone_crossing" else cols).reset_index(drop=True)
        y = y[cols].sort_values(cols[:6] if name == "fct_zone_crossing" else cols).reset_index(drop=True)
        try:
            pd.testing.assert_frame_equal(x.astype(str), y.astype(str))
            same = True
        except AssertionError:
            same = False
        out[name] = {"rows": len(x), "identical": same}
    return out


def noise_sources(x: pd.DataFrame) -> dict:
    x = x[~x.near_switch]
    gap = x.in_elapsed_minutes_per_20nm - x.out_elapsed_minutes_per_20nm
    q = [0.05, 0.25, 0.5, 0.75, 0.95]
    return {
        "inside_minutes": [round(float(v), 1) for v in x.in_elapsed_minutes_per_20nm.quantile(q)],
        "outside_minutes": [round(float(v), 1) for v in x.out_elapsed_minutes_per_20nm.quantile(q)],
        "gap_minutes": [round(float(v), 1) for v in gap.quantile(q)],
        "gap_sd": float(gap.std()),
        "share_outside_under_5_knots": float((x.out_avg_speed_time < 5).mean()),
        "share_inside_under_5_knots": float((x.in_avg_speed_time < 5).mean()),
    }


def report(g: dict, fake: pd.DataFrame, runs: dict | None) -> str:
    det = g["detectable"]
    action = (
        "Continue." if det <= 12 else "Continue, and add October and November 2024." if det <= 20 else
        "Report before and after as a description only, with no causal wording."
    )  # fmt: skip
    lines = [
        "# Gate 2: October, Chesapeake cargo",
        "",
        "Written by `python -m tenknots.gate2`. October rule-off rows only. DESIGN.md was committed first.",
        "",
        "| Number | Value |",
        "|---|---|",
        f"| Smallest detectable effect (80% of the time) | {det:.1f} minutes per 20 miles |",
        f"| Cutoff for a true 5% false-positive rate | {g['cutoff']:.2f} (the usual value is 1.96) |",
        f"| Real day-to-day swing (sd) | {g['sd_day']:.1f} minutes |",
        f"| Crossing noise in a daily average (sd) | {g['sd_noise']:.1f} minutes |",
        f"| Day-to-day carry-over used in the simulation | {g['rho_plan']:.2f} |",
        f"| October cargo crossings used | {g['crossings']} on {g['days']} days |",
        "",
        f"**Decision rule from DESIGN.md:** {action}",
        "",
        "## Where the noise comes from",
        "",
        "Minutes per 20 miles across October cargo crossings, at the 5th, 25th, 50th, 75th and 95th percentiles:",
        "",
        "| | 5% | 25% | 50% | 75% | 95% |",
        "|---|---|---|---|---|---|",
        "| Inside | " + " | ".join(f"{v:.0f}" for v in g["noise"]["inside_minutes"]) + " |",
        "| Outside | " + " | ".join(f"{v:.0f}" for v in g["noise"]["outside_minutes"]) + " |",
        "| Gap | " + " | ".join(f"{v:.0f}" for v in g["noise"]["gap_minutes"]) + " |",
        "",
        f"The gap has a standard deviation of {g['noise']['gap_sd']:.0f} minutes per crossing, mostly from the slow",
        f"tail outside: {g['noise']['share_outside_under_5_knots']:.1%} of crossings average under 5 knots in the "
        f"outside band, against {g['noise']['share_inside_under_5_knots']:.1%} inside. These look like ships "
        "waiting offshore at low speed. The design averages minutes, so a few of them move a whole day.",
        "",
        "## Fake switches",
        "",
        "For each start day from October 9 to 24, October rows were relabeled as if the rule ran for 8 days,",
        "and the full estimate was run. The windows overlap heavily, so this is a check for obvious trouble,",
        "not a test.",
        "",
        f"Estimates ranged from {fake.effect.min():.1f} to {fake.effect.max():.1f} minutes "
        f"(mean {fake.effect.mean():.1f}). {int(((fake.low > 0) | (fake.high < 0)).sum())} of {len(fake)} "
        "intervals left out zero.",
        "",
        "![Fake switches](img/fake_switches.png)",
        "",
    ]
    if runs:
        lines += ["## Rerun", "", "| Table | Rows | Identical |", "|---|---|---|"]
        lines += [f"| {k} | {v['rows']} | {'yes' if v['identical'] else '**no**'} |" for k, v in runs.items()]
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--out", type=Path, default=ROOT / "docs")
    p.add_argument("--compare", type=Path, help="silver folder from an earlier run of the crossing job")
    a = p.parse_args(argv)
    x = october_cargo(a.data)
    g = inference.gate(x, windows=("on_switch",))
    d = inference.daily_series(x, windows=("on_switch",))
    g.update({"crossings": int(len(x)), "days": int(len(d)), "noise": noise_sources(x)})
    fake = fake_switches(x)
    (a.out / "img").mkdir(parents=True, exist_ok=True)
    plot(fake, g["detectable"], a.out / "img" / "fake_switches.png")
    runs = compare_runs(a.compare, a.data / "silver") if a.compare else None
    result = {"gate": g, "fake_switches": fake.astype({"fake_start": str}).to_dict("records"), "rerun": runs}
    (a.out / "gate2.json").write_text(json.dumps(result, indent=2, default=float) + "\n")
    (a.out / "gate2.md").write_text(report(g, fake, runs))
    print(json.dumps(g, indent=2, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

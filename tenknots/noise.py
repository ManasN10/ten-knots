"""Why the smallest detectable effect was 41.4 minutes, from October's rule-off rows only.

    python -m tenknots.noise

Reruns gate 2's calculation (inference.gate) with one input changed at a time, then with candidate fixes,
on the same October cargo crossings at the Chesapeake. No rule-on row is read. Writes docs/noise.md and
docs/noise.json.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from tenknots import gate2, inference

ROOT = Path(__file__).resolve().parents[1]
OUTCOME = "elapsed_minutes_per_20nm"


def knots(x: pd.DataFrame, band: str) -> pd.Series:
    return 1200 / x[f"{band}_{OUTCOME}"]


def detectable(noise: dict, trend: bool = True) -> float:
    idx = pd.date_range(*inference.WINDOWS["on_switch"])
    X = inference.design(idx, idx >= "2025-11-01", np.array(["on_switch"] * len(idx)), trend)
    return inference.calibrate(X, inference._days(idx), inference._lags(len(idx)), noise)[1]


def run(data: Path) -> dict:
    x = gate2.october_cargo(data)
    assert not x.rule_on.any()
    base = inference.gate(x)
    noise = {k: base[k] for k in ("sd_day", "sd_noise", "rho_plan")}
    d = inference.daily_series(x)
    y = d["mean"] - d["mean"].mean()
    nxt = y.reindex(y.index + pd.Timedelta(days=1)).to_numpy()
    ok = ~np.isnan(nxt)
    parts = {
        "published": base["detectable"],
        "crossing_noise_only": detectable({**noise, "sd_day": 0.0}),
        "day_swings_only": detectable({**noise, "sd_noise": 0.0}),
        "without_slope": detectable(noise, trend=False),
        "carry_over_measured": float((y.to_numpy()[ok] * nxt[ok]).mean() / noise["sd_day"] ** 2),
        "carry_over_planned": noise["rho_plan"],
    }

    k = x[~x.near_switch]
    gap = k[f"in_{OUTCOME}"] - k[f"out_{OUTCOME}"]
    slow = {}
    for lo in (2, 5, 8):
        m = (knots(k, "in") < lo) | (knots(k, "out") < lo)
        slow[lo] = {
            "crossings": int(m.sum()),
            "share": float(m.mean()),
            "share_sq_gap": float((gap[m] ** 2).sum() / (gap**2).sum()),
        }

    worst = y.abs().sort_values(ascending=False).index[:3]
    days = []
    x_day = pd.to_datetime(k.local_date)
    for day in worst:
        r = k[x_day == day]
        g = r[f"in_{OUTCOME}"] - r[f"out_{OUTCOME}"]
        i = g.abs().idxmax()
        days.append({
            "date": str(day.date()), "crossings": int(len(r)), "day_mean_vs_october": float(g.mean() - gap.mean()),
            "without_its_slowest": float(g.drop(i).mean() - gap.mean()),
            "slowest_out_knots": float(knots(r.loc[[i]], "out").iloc[0]),
        })  # fmt: skip
    drop_days = {d.date() for d in worst}
    no_worst = inference.gate(x[~pd.to_datetime(x.local_date).dt.date.isin(drop_days)], exclude=drop_days)

    lo, hi = gap.quantile([0.05, 0.95])
    capped = x.copy()
    capped[f"in_{OUTCOME}"] = capped[f"out_{OUTCOME}"] + (capped[f"in_{OUTCOME}"] - capped[f"out_{OUTCOME}"]).clip(
        lo, hi
    )
    okn, ikn = knots(x, "out"), knots(x, "in")
    fixes = {
        "Leave out crawls, under 2 knots in either band (already decided for the season)": x[~inference.slow_crawl(x)],
        "Leave out crossings under 5 knots in the outside band": x[okn >= 5],
        "Leave out crossings under 5 knots in either band": x[(okn >= 5) & (ikn >= 5)],
        f"Cap each crossing's gap at October's 5th and 95th percentiles ({lo:.0f} to {hi:.0f})": capped,
    }
    fix_rows = []
    for name, f in fixes.items():
        g = inference.gate(f)
        fix_rows.append(
            {"fix": name, "crossings": int(len(f)), **{c: g[c] for c in ("detectable", "cutoff", "sd_day", "sd_noise")}}
        )
    thresholds = [
        {
            "outside_knots_below": t,
            "left_out": int((okn < t).sum()),
            "detectable": inference.gate(x[okn >= t])["detectable"],
        }
        for t in (3, 4, 5, 6, 7)
    ]
    return {
        "crossings": int(len(x)),
        "days": int(len(d)),
        "crossings_per_day": {q: float(d["size"].quantile(v)) for q, v in (("min", 0), ("median", 0.5), ("max", 1))},
        "noise": noise,
        "parts": parts,
        "slow": slow,
        "worst_days": days,
        "without_worst_days": no_worst["detectable"],
        "without_worst_days_sd_day": no_worst["sd_day"],
        "fixes": fix_rows,
        "thresholds": thresholds,
    }


def render(r: dict) -> str:
    p = r["parts"]
    s2, s5 = r["slow"][2], r["slow"][5]
    lines = [
        "# Why the smallest detectable effect was 41.4 minutes",
        "",
        "Written by `python -m tenknots.noise`. October rule-off rows only (Chesapeake cargo, "
        f"{r['crossings']} crossings on {r['days']} days): the same rows and calculation as gate 2, with one input "
        "changed at a time. No rule-on row is read.",
        "",
        "## Where the 41.4 comes from",
        "",
        "| If only this were left | Smallest detectable effect |",
        "|---|---|",
        f"| Everything (as published) | {p['published']:.1f} |",
        f"| Crossing noise only (no real day-to-day swing) | {p['crossing_noise_only']:.1f} |",
        f"| Day-to-day swing only (no crossing noise) | {p['day_swings_only']:.1f} |",
        f"| Everything, but no seasonal slope in the design | {p['without_slope']:.1f} |",
        "",
        f"- **Days with few crossings are not the problem.** Every October day had at least "
        f"{r['crossings_per_day']['min']:.0f} cargo crossings (median {r['crossings_per_day']['median']:.0f}).",
        f"- **The plan's carry-over is cautious.** Neighbouring days were assumed to be at least "
        f"{p['carry_over_planned']:.1f} alike; October measured {p['carry_over_measured']:.2f}. This is kept: "
        "the floor is in DESIGN.md.",
        f"- **The slope costs about {p['published'] - p['without_slope']:.0f} minutes.** It stays: DESIGN.md chose it "
        "because without it, seasonal drift looks like a rule effect.",
        "",
        "## Slow ships drive both kinds of noise",
        "",
        f"{s5['crossings']} crossings ({s5['share']:.1%}) averaged under 5 knots in a band, and they carry "
        f"{s5['share_sq_gap']:.0%} of the squared gap. The {s2['crossings']} crawls under 2 knots alone carry "
        f"{s2['share_sq_gap']:.0%}. The three most extreme days each come down to one of them:",
        "",
        "| Day | Crossings | Day's gap vs October | Without its slowest crossing | That crossing, outside |",
        "|---|---|---|---|---|",
        *[
            f"| {d['date']} | {d['crossings']} | {d['day_mean_vs_october']:+.0f} | {d['without_its_slowest']:+.0f} | "
            f"{d['slowest_out_knots']:.1f} knots |"
            for d in r["worst_days"]
        ],  # fmt: skip
        "",
        f"Without those three days the smallest detectable effect is {r['without_worst_days']:.1f}, and the real "
        f'day-to-day swing left over is {r["without_worst_days_sd_day"]:.1f}: the "weather" in October\'s day-to-day '
        "swing was mostly a few slow ships.",
        "",
        "## Fixes, measured the same way",
        "",
        "| Fix | Crossings kept | Smallest detectable | Cutoff | Day swing sd | Crossing noise sd |",
        "|---|---|---|---|---|---|",
        *[
            f"| {f['fix']} | {f['crossings']} | {f['detectable']:.1f} | {f['cutoff']:.2f} | {f['sd_day']:.1f} | "
            f"{f['sd_noise']:.1f} |"
            for f in r["fixes"]
        ],  # fmt: skip
        "",
        "Leaving out slow crossings outside, at other thresholds:",
        "",
        "| Outside under | Left out | Smallest detectable |",
        "|---|---|---|",
        *[f"| {t['outside_knots_below']} knots | {t['left_out']} | {t['detectable']:.1f} |" for t in r["thresholds"]],
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    r = run(ROOT / "data")
    (ROOT / "docs" / "noise.json").write_text(json.dumps(r, indent=2, default=float) + "\n")
    (ROOT / "docs" / "noise.md").write_text(render(r))
    print("docs/noise.md written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

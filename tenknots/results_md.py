"""docs/results.md: every season result in plain words, with where they agree and disagree.

    python -m tenknots.results_md

Reads data/gold/season_effects.json and docs/results/effects.json (first window, as published). Agreement is
judged by whether two intervals overlap, which the text says in so many words.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = {
    "main": "April-May 2026",
    "pooled": "both 2025-26 windows pooled",
    "on_switch": "October-November 2025",
    "april_may_2024": "April-May 2024",
    "april_may_both_years": "April-May 2024 and 2026 pooled",
}


def fmt(x, d=1):
    return "n/a" if x is None else f"{x:,.{d}f}".replace("-", "−")


def ci(r):
    if r is None or r["effect"] is None:
        return "not estimable" + (f" ({r['note']})" if r and r.get("note") else "")
    return f"{fmt(r['effect'])} ({fmt(r['low'])} to {fmt(r['high'])})"


def overlap(a, b) -> bool:
    return a["low"] <= b["high"] and b["low"] <= a["high"]


def get(e, name, spec="main", zone="CHES", rule=True):
    r = [x for x in e if x["name"] == name and x["spec"] == spec and x["zone"] == zone and x["five_knot_rule"] == rule]
    return r[0] if r else None


def render() -> str:
    s = json.loads((ROOT / "data" / "gold" / "season_effects.json").read_text())
    e = s["effects"]
    first = next(r for r in json.loads((ROOT / "docs" / "results" / "effects.json").read_text())["effects"]
                 if r["name"] == "main")  # fmt: skip
    main, onsw = get(e, "estimate"), get(e, "estimate", "on_switch")
    agree = overlap(main, onsw) and overlap(main, first)
    lines = [
        "# Season results in plain words",
        "",
        "Written by `python -m tenknots.results_md` from `data/gold/season_effects.json` (copied to "
        "`docs/results/season_effects.csv`). All numbers are extra minutes per 20 nautical miles inside the zone, "
        "relative to just outside it, with the rule on, with 95% intervals, unless a row says otherwise. Design: "
        f"`DESIGN.md` and its amendment (`{s['amendment_commit'][:7]}`).",
        "",
        "## The answer",
        "",
        f"**Main result (April-May 2026, Chesapeake cargo): {ci(main)}.** The rule switched off on May 1. The "
        f"smallest effect this window could reliably detect was {fmt(main['detectable'])} minutes.",
        "",
        "## Do the two switches agree?",
        "",
        f"- Switch-off, April-May 2026: {ci(main)}",
        f"- Switch-on, October-November 2025, under the same new rules: {ci(onsw)}",
        f"- Switch-on, as published before the amendment: {ci(first)}",
        "",
        (
            "**They agree:** the intervals overlap. "
            if agree
            else "**They disagree:** the intervals don't all overlap, and this is the headline problem. "
        )  # fmt: skip
        + f"Pooled, the two windows give {ci(get(e, 'estimate', 'pooled'))}.",
        "",
        "## Every season estimate",
        "",
        "| Result | Window | Port | Group | 5-knot rule | Estimate (95% interval) | Unit | Crossings | Note |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in e:
        lines.append(
            f"| {r['name'].replace('_', ' ')} | {SPEC.get(r['spec'], r['spec'])} | {r['zone']} | {r['group']} | "
            f"{'yes' if r['five_knot_rule'] else 'no'} | {ci(r) if r['effect'] is not None else 'not estimable'} | "
            f"{r['unit']} | {r['crossings']} | {r['note']} |"
        )
    f = s.get("fake_switches") or {}
    d = s["descriptive"]
    w = d["whole_season_on_minus_off"]
    share = d["inside_share_miles_under_10_knots"]
    check = get(e, "switch_check_under_5_knots_outside", rule=False)
    lines += [
        "",
        "## Checks",
        "",
        f"- **The 5-knot rule.** Leaving out ships under 5 knots outside was chosen after the November result was "
        f"seen. Without it, the main result is {ci(get(e, 'estimate', rule=False))}. The share of such ships "
        f"changed by {ci(check)} percentage points at the switch: {check['note'].lower()}.",
        (
            f"- **Fake switches.** {f['fakes']} fake switches with the main window's shape, placed in winter when "
            f"the rule never changes, ranged from {fmt(f['effect_min'])} to {fmt(f['effect_max'])} "
            f"(sd {fmt(f['effect_sd'])}). {f['share_at_least_as_large_as_real']:.0%} were as large as the real one, "
            f"and {f['share_left_out_zero']:.0%} of their intervals left out zero."
        )
        if f
        # fmt: skip
        else "- **Fake switches.** Not run.",
        f"- **Whole season, rule on against off (description only, misleading on purpose).** Daily gap "
        f"{fmt(w['gap_on'])} on {w['days_on']} rule-on days against {fmt(w['gap_off'])} on {w['days_off']} rule-off "
        f"days: a difference of {fmt(w['difference'])}. This mixes winter weather and traffic with the rule, which "
        "is why the estimates compare days just before and after each switch instead.",
        f"- **Share of miles under 10 knots** inside the zone, Chesapeake cargo, whole season: "
        f"{share.get('true', float('nan')):.0%} with the rule on and {share.get('false', float('nan')):.0%} with it "
        "off. NOAA reported 78% under 10 knots for the Chesapeake in 2018-2019.",
        "",
        "## What disagrees, or is weak",
        "",
    ]
    weak = [r for r in e if r["effect"] is not None and r["low"] <= 0 <= r["high"] and r["unit"].startswith("minutes")]
    weak_lines = [
        f"- {r['name'].replace('_', ' ')}, {SPEC.get(r['spec'], r['spec'])}, {r['zone']}: {ci(r)}, an interval "
        "that includes zero"
        for r in weak
    ]
    lines += weak_lines or ["- No minutes estimate has an interval that includes zero."]
    nan = [r for r in e if r["effect"] is None]
    lines += [
        f"- {r['name'].replace('_', ' ')}, {SPEC.get(r['spec'], r['spec'])}, {r['zone']}: {r['note']}" for r in nan
    ]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    (ROOT / "docs" / "results.md").write_text(render())
    print("docs/results.md written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

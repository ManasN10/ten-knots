"""The public page: one static file, no server (piece 4, step 6).

    python -m tenknots.site     # site/index.html, site/img/, site/dbt/

Every number comes from a file the code wrote: data/gold/season_effects.json, data/gold/season_charts.json,
docs/results/effects.json (the first window, as published), docs/results/benchmark_results.csv and
docs/containers.json. Building the page publishes nothing: it goes live only when the owner turns on GitHub Pages.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
REPO = "https://github.com/ManasN10/ten-knots"
CSS = """
body{font:16px/1.55 system-ui,-apple-system,Segoe UI,sans-serif;color:#111827;max-width:46rem;margin:0 auto;
padding:1.2rem}h1{font-size:1.6rem;line-height:1.25}h2{font-size:1.15rem;margin-top:2.2rem}
img{width:100%;height:auto}table{border-collapse:collapse;width:100%;font-size:.9rem}td,th{padding:.3rem .4rem;
border-bottom:1px solid #e5e7eb;text-align:left}td.n{text-align:right;font-variant-numeric:tabular-nums}
.lead{font-size:1.15rem}.muted{color:#4b5563}a{color:#1d4ed8}
"""


def day(s: str) -> str:
    d = dt.date.fromisoformat(s)
    return f"{d:%B} {d.day}"


def fmt(x: float, d: int = 1) -> str:
    return f"{x:,.{d}f}".replace("-", "−")


def find(rows, name, spec="main", zone="CHES", rule=True):
    return next(r for r in rows if r["name"] == name and r["spec"] == spec and r["zone"] == zone
                and r["five_knot_rule"] == rule)  # fmt: skip


def ci(r) -> str:
    if r["effect"] is None:
        return "not estimable"
    return f"{fmt(r['effect'])} ({fmt(r['low'])} to {fmt(r['high'])})"


def render() -> str:
    s = json.loads((ROOT / "data" / "gold" / "season_effects.json").read_text())
    c = json.loads((ROOT / "data" / "gold" / "season_charts.json").read_text())
    first = next(r for r in json.loads((ROOT / "docs" / "results" / "effects.json").read_text())["effects"]
                 if r["name"] == "main")  # fmt: skip
    cont = json.loads((ROOT / "docs" / "containers.json").read_text())
    b = pd.read_csv(ROOT / "docs" / "results" / "benchmark_results.csv").set_index(["query", "layout"]).seconds
    mw = json.loads((ROOT / "data" / "gold" / "season_main_window.json").read_text())
    gate = json.loads((ROOT / "docs" / "season_gate.json").read_text())
    e = s["effects"]
    main, nofive, pooled = find(e, "estimate"), find(e, "estimate", rule=False), find(e, "estimate", "pooled")
    onsw = find(e, "estimate", "on_switch")
    check = find(e, "switch_check_under_5_knots_outside", rule=False)
    f = s["fake_switches"]
    rows = [("Spring 2026, Chesapeake (main result)", main), ("Spring 2026, without the 5-knot rule", nofive),
            ("Fall 2025 and spring 2026, pooled", pooled), ("Fall 2025, with the season's rules", onsw),
            ("Fall 2025, as first published", first)]  # fmt: skip
    for spec, label in [("april_may_2024", "Spring 2024 alone"),
                        ("april_may_both_years", "Spring 2024 and spring 2026, pooled")]:  # fmt: skip
        r = [x for x in e if x["name"] == "estimate" and x["spec"] == spec and x["five_knot_rule"]]
        rows += [(label, r[0])] if r else []
    for z, label in [("NYNJ", "New York, spring 2026"), ("DELB", "Delaware Bay, spring 2026"),
                     ("MORE", "Morehead City, spring 2026")]:  # fmt: skip
        rows.append((label, find(e, "other_port", zone=z)))
    jump = [x for x in e if x["name"] == "other_port_no_position_jumps" and x["zone"] == "NYNJ"]
    extra = {"New York, spring 2026": f"; {ci(jump[0])} without its one position jump" if jump else ""}
    table = "".join(f"<tr><td>{html.escape(n)}</td><td class=n>{ci(r)}{extra.get(n, '')}</td></tr>" for n, r in rows)
    sp, sd = c["speed_spread"], c["speed_distance"]
    y24, both = find(e, "estimate", "april_may_2024"), find(e, "estimate", "april_may_both_years")
    ext = mw["extension_2024"]
    runs = " and ".join(f"{day(a)} to {day(b)}" for a, b in ext["slow_zone_runs"])
    p = [
        "<!doctype html><html lang=en><meta charset=utf-8>",
        "<meta name=viewport content='width=device-width,initial-scale=1'>",
        "<title>Ten Knots: what the seasonal 10-knot rule costs cargo ships in time at the Chesapeake entrance</title>",
        f"<style>{CSS}</style>",
        "<h1>Ten Knots: what the seasonal 10-knot rule costs cargo ships in time at the Chesapeake entrance</h1>",
        f"<p class=lead>With the rule on, cargo ships took <b>{fmt(main['effect'])} more minutes per 20 nautical "
        f"miles</b> inside the zone than just outside it (95% interval {fmt(main['low'])} to {fmt(main['high'])}), "
        "measured as the rule switched off on May 1, 2026.</p>",
        f"<p>The same switch-off a year earlier, in spring 2024, gives {ci(y24)}, but that estimate is weak. "
        f"Voluntary slow zones off the Chesapeake took out {ext['slow_zone_days_left_out']} of its "
        f"{ext['days_in_window']} days ({runs}), including the days on either side of the switch. With so few days "
        f"left, it would reliably notice an effect (8 times out of 10) only if the effect were "
        f"{fmt(gate['april_may_2024']['detectable'])} minutes or more; spring 2026 can notice one as small as "
        f"{fmt(gate['main']['detectable'])}. Pooling spring 2024 with spring 2026 gives {ci(both)}.</p>",
        f"<p class=muted>When the rule switched on in November 2025, the first estimate, published before this "
        f"season's analysis, was {fmt(first['effect'])} minutes ({fmt(first['low'])} to {fmt(first['high'])}); it "
        "was released as a description only, because that window was too short to measure reliably. A 2020 "
        "government study of 2017 data implies about 33.</p>",
        "<h2>Speed spread, with the rule on and off</h2>",
        f"<p>Inside the zone, {sp['share_over_10_on']:.0%} of cargo miles were sailed above 10 knots in April and "
        f"{sp['share_over_10_off']:.0%} in May.</p><img src=img/season_speed_spread.svg alt='Speed spread'>",
        "<h2>Speed by distance from the entrance</h2>",
        f"<p>Average inside-band speed: {fmt(sd['inside_knots_on'])} knots in April, {fmt(sd['inside_knots_off'])} "
        "in May. The outside band, past the 20-mile zone edge, has the same weather and no rule.</p>",
        "<img src=img/season_speed_distance.svg alt='Speed by distance'>",
        "<h2>Every result</h2>",
        "<p>Fall 2025 is the switch-on, October 1 to November 8, 2025; spring is April and May, around the "
        'switch-off on May 1. Fall 2025 appears twice: "as first published" is the original estimate, made before '
        "this season's analysis, and \"with the season's rules\" is the same switch-on measured again after "
        "leaving out ships crawling or waiting offshore and trips cut short by the edge of the data, as every other "
        "season result does.</p>",
        "<img src=img/season_all_results.svg alt='All results'>",
        f"<table><tr><th>Estimate</th><th>Extra minutes per 20 miles (95% interval)</th></tr>{table}</table>",
        f"<p class=muted>Container ships (inferred from where they dock; {cont['right_by_name']} of "
        f"{cont['checked']} confirmed by "
        "name, so exploratory) are in the full table on GitHub.</p>",
        "<h2>How it was tested</h2><ul>",
        "<li>The design, including when to call a result a description only, was committed to GitHub before any "
        "rule-on data was read, and the code refuses to read it otherwise. The season's rules were added in a "
        "second commit before April was opened.</li>",
        "<li>One rule, leaving out ships under 5 knots outside (waiting offshore), was chosen after the November "
        "result was seen. That is why the unseen April-May window carries the main result, and every result is "
        f"shown without the rule too. The share of such ships did not change at the switch ({ci(check)} "
        "percentage points).</li>",
        f"<li>Fake switches: the same estimate at {f['fakes']} fake switch dates in winter, when the rule never "
        f"changes, ranged from {fmt(f['effect_min'])} to {fmt(f['effect_max'])}; "
        f"{f['share_at_least_as_large_as_real']:.0%} were as large as the real one.</li>",
        "<li>A made-up season with a planted 30-minute effect runs through the whole pipeline on every change; "
        "the build fails unless the estimate recovers it.</li></ul>",
        "<img src=img/season_fake_switches.svg alt='Fake switches'>",
        "<h2>The storage benchmark</h2>",
        "<p>30 days of national positions stored three ways. Sorting by map cell made the corridor query for one "
        f"day {fmt(b['Q1', 'A'] / b['Q1', 'C'])} times faster than unsorted files, but the one-ship query was "
        f"slower than with sorting by ship: {fmt(b['Q3', 'C'], 2)} s against {fmt(b['Q3', 'B'], 2)} s. No layout "
        "wins every query.</p>",
        "<h2>What this can't tell you</h2><ul>",
        "<li>Proof that the rule alone did it. These are one switch-on and one switch-off, shared by every port. "
        "Anything else that changed on exactly those dates would look the same.</li>",
        "<li>Whether any ship followed the rule. This measures time, not compliance.</li>",
        "<li>Anything about whales: the rule's purpose is not measured here.</li>",
        "<li>Whether the rule is worth it. That is not this project's question.</li></ul>",
        "<h2>Links</h2><ul>",
        f"<li><a href='{REPO}'>Code</a> and <a href='{REPO}/blob/main/DESIGN.md'>the design, with its amendment</a>"
        "</li><li><a href=dbt/index.html>Warehouse docs (dbt)</a></li>",
        f"<li><a href='{REPO}/blob/main/docs/results.md'>Results in plain words</a></li>",
        "<li>Data: <a href='https://hub.marinecadastre.gov/pages/vesseltraffic'>NOAA AIS</a>; rule: "
        "<a href='https://www.ecfr.gov/current/title-50/chapter-II/subchapter-C/part-224/section-224.105'>50 CFR "
        "224.105</a></li></ul>",
    ]
    return "\n".join(p) + "\n"


def main() -> int:
    (SITE / "img").mkdir(parents=True, exist_ok=True)
    for name in ["season_speed_spread", "season_speed_distance", "season_all_results", "season_fake_switches"]:
        shutil.copy(ROOT / "docs" / "img" / f"{name}.svg", SITE / "img" / f"{name}.svg")
    dbt = ROOT / "dbt" / "target" / "static_index.html"
    if dbt.exists():
        (SITE / "dbt").mkdir(exist_ok=True)
        shutil.copy(dbt, SITE / "dbt" / "index.html")
    (SITE / "index.html").write_text(render())
    print(f"wrote {SITE / 'index.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

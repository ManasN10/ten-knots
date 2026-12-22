"""Write README.md from the files the pipeline wrote, so no number is typed by hand.

    python -m tenknots.readme      (make readme)

Copies data/gold/effects.json, effects.csv and charts.json to docs/results/, writes docs/results/summary.json
(positions and crossings counted from data/), then renders README.md. Each number's source is listed at the end.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
from pathlib import Path

import pandas as pd

from tenknots import inference, load

ROOT = Path(__file__).resolve().parents[1]
WINDOW = tuple(pd.Timestamp(d).date() for d in inference.WINDOWS["on_switch"])


def summarize(data: Path) -> dict:
    m = pd.DataFrame(load.read_manifest(data).values())
    m = m[(m.status == "ok") & m.date.between(str(WINDOW[0]), str(WINDOW[1]))]
    fct = pd.read_parquet(data / "silver" / "fct_zone_crossing" / "zone_id=CHES")
    fct = fct[fct.local_date.between(*WINDOW)]
    return {
        "window": [str(WINDOW[0]), str(WINDOW[1])],
        "days_loaded": int(len(m)),
        "positions_read": int(m.rows_total.astype(int).sum()),
        "positions_in_region": int(m.rows_region.astype(int).sum()),
        "crossings_all": int(len(fct)),
        "crossings_cargo": int((fct.ship_group == "cargo").sum()),
    }


def fmt(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace("-", "−")


def render(s: dict, e: dict, g1: dict, g2: dict, charts: dict, incidents: list[str]) -> str:
    eff = {r["name"]: r for r in e["effects"]}
    main, knots = eff["main"], eff["knots"]
    desc = e["descriptive"]
    det = g2["gate"]["detectable"]
    causal = det <= 20
    sp, sd = charts["speed_spread"], charts["speed_distance"]
    off, on = desc["false"], desc["true"]
    direction = "more" if main["effect"] >= 0 else "fewer"
    if causal:
        answer = (
            f"The seasonal 10-knot rule added about **{fmt(main['effect'])} minutes per 20 nautical miles** to cargo "
            f"ships' trips through the Chesapeake Bay entrance (95% interval {fmt(main['low'])} to "
            f"{fmt(main['high'])}). A 2020 government study of 2017 data implies about 33."
        )
    else:
        answer = (
            f"After the rule switched on, cargo ships at the Chesapeake entrance took **{fmt(abs(main['effect']), 1)} "
            f"{direction} minutes per 20 nautical miles** inside the zone, relative to the water just outside it, "
            f"than in October, after adjusting for direction, ship length, a seasonal slope and day of week (95% "
            f"interval {fmt(main['low'], 1)} to {fmt(main['high'], 1)}). This is a before-and-after description, not "
            f"a causal estimate: days are so noisy that October alone would catch an effect only if it were about "
            f"{fmt(det)} minutes or more (80% of the time), so the plan committed in advance calls for description."
        )
    secondary = [r for n, r in eff.items() if n not in ("main",)]
    sec_lines = "\n".join(
        f"| {r['name'].replace('_', ' ')} | {r['group']} | "
        + (
            "not estimable | | "
            if r["effect"] is None
            else f"{fmt(r['effect'], 1)} | {fmt(r['low'], 1)} to {fmt(r['high'], 1)} | "
        )
        + f"{r['unit']} | {int(r['days'])} | {r['note']} |"
        for r in secondary
    )
    lines = [
        "# Ten Knots",
        "",
        "How much time does the seasonal 10-knot speed rule for right whales add to a cargo ship's trip into the",
        "Chesapeake Bay? A pipeline over NOAA's public ship-position data, with the analysis plan committed before",
        "any rule-on number was computed.",
        "",
        "## The question and the answer",
        "",
        answer,
        "",
        "## Three measured numbers",
        "",
        "| | |",
        "|---|---|",
        f"| Ship positions read | {fmt(s['positions_read'])} ({s['days_loaded']} daily files, "
        f"{s['window'][0]} to {s['window'][1]}) |",
        f"| Complete zone crossings | {fmt(s['crossings_all'])}, of which {fmt(s['crossings_cargo'])} cargo |",
        f"| Change in the inside-minus-outside gap | {fmt(main['effect'], 1)} minutes per 20 miles "
        f"({fmt(main['low'], 1)} to {fmt(main['high'], 1)}) |",
        "",
        "![Speed spread](docs/img/speed_spread.png)",
        "",
        f"Inside the zone, {sp['share_over_10_off']:.0%} of cargo miles were sailed above 10 knots before November 1"
        f" and {sp['share_over_10_on']:.0%} from November 1 to 8.",
        "",
        "![Speed by distance](docs/img/speed_distance.png)",
        "",
        f"Pooling all cargo miles, ships averaged {fmt(sd['inside_knots_off'], 1)} knots in the inside band before the "
        f"switch and {fmt(sd['inside_knots_on'], 1)} after (the typical single crossing was a little faster: median "
        f"{fmt(off['inside_knots_median'], 1)} and {fmt(on['inside_knots_median'], 1)}). The outside band, past the "
        "20-mile zone edge, is the comparison.",
        "",
        "## How it works",
        "",
        "```mermaid",
        "flowchart LR",
        "  A[NOAA daily files<br/>about 8M positions each] -->|DuckDB| B[Regional Parquet]",
        "  B -->|Spark SQL| C[Zone crossings]",
        "  C --> D[Daily gap series]",
        "  D -->|regression + simulated cutoff| E[Effects and charts]",
        "```",
        "",
        "1. `tenknots/load.py` downloads each day, checks size and hash, and keeps the East Coast as Parquet (UTC).",
        "2. `sql/crossings.sql` turns positions into crossings of each zone, one per ship per stay in the corridor.",
        "3. Each crossing gets minutes per 20 miles inside (5 to 18 miles out) and outside (22 to 35 miles).",
        "4. `tenknots/inference.py` averages the inside-minus-outside gap by day and regresses it on the rule,",
        "   a seasonal slope and day of week, with Newey-West errors and a cutoff set by simulation.",
        "5. Rule-on data stays sealed in code until `DESIGN.md` is committed and pushed.",
        "",
        "## How sure this is",
        "",
        f"- **One port, one switch.** {fmt(s['crossings_cargo'])} cargo crossings, but only one switch-on event. "
        "Anything else that changed on November 1 could be mistaken for the rule.",
        f"- **Noisy days.** October alone could detect an effect of {fmt(det, 1)} minutes 80% of the time "
        f"([gate 2](docs/gate2.md)). A small share of ships move very slowly outside the zone, as if waiting, and "
        "they swing daily averages.",
        f"- **Only {on['days']} rule-on days** (November 1 to 8) before a voluntary slow zone was announced off "
        "Virginia Beach.",
        f"- **Speeds before and after.** Median cargo speed inside the zone went from "
        f"{fmt(off['inside_knots_median'], 1)} to {fmt(on['inside_knots_median'], 1)} knots; outside, from "
        f"{fmt(off['outside_knots_median'], 1)} to {fmt(on['outside_knots_median'], 1)}. In knots, the model gives "
        f"{fmt(knots['effect'], 2)} ({fmt(knots['low'], 2)} to {fmt(knots['high'], 2)}).",
        f"- **Checks that could have warned of trouble.** Tugs, whose speeds barely moved in the 2017 study, "
        "changed by "
        f"{fmt(eff['tugs_knots']['effect'], 2)} knots ({fmt(eff['tugs_knots']['low'], 2)} to "
        f"{fmt(eff['tugs_knots']['high'], 2)}). Using the inside band alone gives "
        f"{fmt(eff['inside_only']['effect'], 1)} minutes, close to the main result, so ships do not seem to make up "
        "time outside. Dropping the seasonal slope moves the estimate to "
        f"{fmt(eff['no_seasonal_slope']['effect'], 1)}: the daily gap was already drifting up in late October.",
        f"- **Data checks passed** ([gate 1](docs/gate1.md)): {g1['files']['files_ok']} of "
        f"{g1['files']['files_expected']} files, {fmt(g1['cargo_per_day'], 1)} cargo crossings a day, "
        f"{g1['reach']:.0%} of crossings reach both bands. Zone lines were checked against NOAA's shapes "
        "([zones](docs/zones.md)).",
        "",
        "Every secondary result named in `DESIGN.md`, whatever it shows:",
        "",
        "| Result | Ships | Estimate | Interval | Unit | Days | Note |",
        "|---|---|---|---|---|---|---|",
        sec_lines,
        "",
        "![All results](docs/img/all_results.png)",
        "",
        "## Run it yourself",
        "",
        "Needs Python 3.12 or 3.13 and Java 17 or 21. The sample is a made-up season, so nothing is downloaded.",
        "",
        "```sh",
        "make setup",
        "make test",
        "make sample",
        "```",
        "",
        "## What went wrong",
        "",
        *[f"- {x}" for x in incidents],
        "",
        "More in [docs/incidents.md](docs/incidents.md).",
        "",
        "## Sources",
        "",
        "- Ship positions: NOAA Office for Coastal Management, AIS daily files, "
        "https://www.fisheries.noaa.gov/inport/item/77594",
        "- The rule: 50 CFR 224.105. Zone shapes: NOAA Fisheries, https://www.fisheries.noaa.gov/inport/item/70994",
        "- Voluntary slow zones: NOAA Fisheries bulletins, listed in `data_ref/slow_zones.csv`",
        "- Waves: NDBC buoy 44099, https://www.ndbc.noaa.gov/station_page.php?station=44099",
        "- Industrial Economics et al. (2020), economic analysis of the vessel speed rule, 2017 data: "
        "https://tethys.pnl.gov/sites/default/files/publications/Industrial_economics_et_al_2020.pdf",
        "- NOAA Fisheries' own North Atlantic Right Whale Speed Zone Dashboard, which reports speeds in the zones: "
        "https://www.fisheries.noaa.gov/endangered-species-conservation/north-atlantic-right-whale-speed-zone-dashboard",
        "",
        "## Where each number comes from",
        "",
        "Positions and crossings: `docs/results/summary.json`. Estimates and before-and-after numbers: "
        "`docs/results/effects.json`. Chart numbers: `docs/results/charts.json`. Gates: `docs/gate1.json`, "
        "`docs/gate2.json`. All are written by the code; `make readme` rebuilds this file from them.",
        "",
        f"Design committed before any rule-on result: `{e['design_commit'][:7]}`.",
        "",
    ]
    return "\n".join(lines)


def incidents(path: Path, n: int = 3) -> list[str]:
    rows = [r for r in path.read_text().splitlines() if r.startswith("| 20")]
    picked = []
    for r in rows[:n]:
        c = [x.strip() for x in r.strip("|").split("|")]
        picked.append(f"**{c[1]}.** {c[2]}. Caught now by {c[3]}.")
    return picked


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    a = p.parse_args(argv)
    res = ROOT / "docs" / "results"
    res.mkdir(parents=True, exist_ok=True)
    for f in ("effects.json", "effects.csv", "charts.json"):
        shutil.copy(a.data / "gold" / f, res / f)
    s = summarize(a.data)
    s["written_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (res / "summary.json").write_text(json.dumps(s, indent=2) + "\n")
    e = json.loads((res / "effects.json").read_text())
    g1 = json.loads((ROOT / "docs" / "gate1.json").read_text())
    g2 = json.loads((ROOT / "docs" / "gate2.json").read_text())
    charts = json.loads((res / "charts.json").read_text())
    (ROOT / "README.md").write_text(render(s, e, g1, g2, charts, incidents(ROOT / "docs" / "incidents.md")))
    print("README.md written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

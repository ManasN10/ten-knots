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
        **season(data),
    }


SEASON = ("2025-10-01", "2026-05-31")
EXTENSION = ("2024-04-01", "2024-05-31")


def season(data: Path) -> dict:
    """Scale of what was loaded: the 2025-26 season, and the 2024 extension window, each counted on its own
    (padding days loaded to finish crossings at a window's edge are counted separately)."""
    m = pd.DataFrame(load.read_manifest(data).values())
    m = m[m.status == "ok"].assign(date=lambda d: d.date.astype(str))

    def part(lo, hi):
        x = m[(m.date >= lo) & (m.date <= hi)]
        return x, {"days": int(len(x)), "positions_read": int(x.rows_total.astype(int).sum()),
                   "positions_kept": int(x.rows_region.astype(int).sum()),
                   "gb": round(x.bytes.astype(int).sum() / 1e9, 1)}  # fmt: skip

    s, sd = part(*SEASON)
    e, ed = part(*EXTENSION)
    return {
        "season_days": sd["days"],
        "season_first": SEASON[0],
        "season_last": SEASON[1],
        "season_positions_read": sd["positions_read"],
        "season_positions_kept": sd["positions_kept"],
        "season_gb_downloaded": sd["gb"],
        "extension_days": ed["days"],
        "extension_positions_read": ed["positions_read"],
        "padding_days": int(len(m) - len(s) - len(e)),
        "all_days_loaded": int(len(m)),
        "all_positions_read": int(m.rows_total.astype(int).sum()),
        "all_gb_downloaded": round(m.bytes.astype(int).sum() / 1e9, 1),
    }


QUERIES = {
    "Q1": "one corridor, one day",
    "Q2": "one corridor, all {days} days",
    "Q3": "one ship, all {days} days",
    "Q4": "the full crossing job, four ports",
}


def engineering(s: dict, bench: pd.DataFrame, engines: pd.DataFrame, match: dict) -> list[str]:
    fct = next(r for r in match["tables"] if r["table"] == "fct_zone_crossing")
    sec = bench.pivot(index="query", columns="layout", values="seconds")
    days = int(bench.files_read.max())
    lines = [
        "## The engineering",
        "",
        f"The whole season is loaded: {s['season_days']} daily files ({s['season_first']} to {s['season_last']}, "
        f"{fmt(s['season_gb_downloaded'], 1)} GB compressed), {fmt(s['season_positions_read'])} positions read and "
        f"{fmt(s['season_positions_kept'])} kept for the East Coast. The 2024 extension adds "
        f"{s['extension_days']} days ({fmt(s['extension_positions_read'])} positions), and "
        f"{s['padding_days']} more days "
        f"were loaded only to finish crossings at a window's edge: {fmt(s['all_positions_read'])} positions and "
        f"{fmt(s['all_gb_downloaded'], 1)} GB in all.",
        "",
        f"**Two engines, one answer.** The same `sql/crossings.sql` run in Spark and in DuckDB on the first window "
        f"gives the same {fmt(fct['spark_rows'])} crossings, every column within {match['tolerance']:g} "
        f"(`docs/engine_match.md`). DuckDB took {fmt(match['duckdb_seconds'], 0)} seconds and Spark "
        f"{fmt(match['spark_seconds'], 0)} on this laptop.",
        "",
        "**Loading NOAA's files** (compressed CSV to Parquet, same rows kept by both):",
        "",
        "| Days | DuckDB, seconds | Spark, seconds |",
        "|---|---|---|",
        *[f"| {int(r.days)} | {fmt(r.duckdb_seconds, 1)} | {fmt(r.spark_seconds, 1)} |" for r in engines.itertuples()],
        "",
        ("DuckDB is faster at every size here. " if (engines.duckdb_seconds < engines.spark_seconds).all() else "")
        + "Spark is used for the crossing job because the same SQL runs "
        "unchanged on a cluster (`infra/`) when the data outgrows one machine.",
        "",
        f"**Storage layout** (`docs/benchmark.md`): {days} days of national positions, the same rows stored "
        "three ways, median seconds in local Spark:",
        "",
        "| Query | A: unsorted | B: by ship, time | C: by H3 cell |",
        "|---|---|---|---|",
        *[
            f"| {q}: {name.format(days=days)} | " + " | ".join(fmt(sec.loc[q, lay], 2) for lay in "ABC") + " |"
            for q, name in QUERIES.items()
        ],  # fmt: skip
        "",
        f"Sorting by place makes the corridor queries fastest, but the one-ship query is "
        f"{sec.loc['Q3', 'C'] / sec.loc['Q3', 'B']:.0f} times faster sorted by ship: no single order wins every "
        "query. The full crossing job reads everything, so layout barely changes it.",
        "",
    ]
    return lines


def fmt(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace("-", "−")


def day(s: str) -> str:
    d = dt.date.fromisoformat(s)
    return f"{d:%B} {d.day}"


def season_lines(se: dict, sc: dict, gate: dict, mw: dict) -> tuple[str, list[str]]:
    """The season answer and its section, from data/gold/season_effects.json and season_charts.json."""
    from tenknots.season_result import branch  # DESIGN.md's decision rule, the same code the gate used

    def get(name, spec="main", zone="CHES", rule=True):
        r = [x for x in se["effects"] if x["name"] == name and x["spec"] == spec and x["zone"] == zone
             and x["five_knot_rule"] == rule]  # fmt: skip
        return r[0] if r else None

    def ci(r, d=1):
        if r is None or r["effect"] is None:
            return "not estimable"
        return f"{fmt(r['effect'], d)} ({fmt(r['low'], d)} to {fmt(r['high'], d)})"

    m, det = get("estimate"), gate["main"]["detectable"]
    if det <= 20 and m["effect"] is not None:
        answer = (
            f"At the Chesapeake Bay entrance, the seasonal 10-knot rule added about **{fmt(m['effect'], 1)} minutes "
            f"per 20 nautical miles** to cargo ships' trips (95% interval {fmt(m['low'], 1)} to {fmt(m['high'], 1)}), "
            "measured as the rule switched off on May 1, 2026. A 2020 government study of 2017 data implies about 33."
        )
    else:
        answer = (
            f"With the rule on, cargo ships took {ci(m)} more minutes per 20 nautical miles inside the zone than just "
            f"outside it, April against May 2026. Description only: this window could detect only about {fmt(det)}."
        )
    y24, both, ext = get("estimate", "april_may_2024"), get("estimate", "april_may_both_years"), mw["extension_2024"]
    runs = " and ".join(f"{day(a)} to {day(b)}" for a, b in ext["slow_zone_runs"])
    det24 = gate["april_may_2024"]["detectable"]
    answer += (
        f"\n\nThe same switch-off a year earlier, in spring 2024, gives {ci(y24)}, but that estimate is weak. "
        f"Voluntary slow zones off the Chesapeake took out {ext['slow_zone_days_left_out']} of its "
        f"{ext['days_in_window']} days ({runs}), including the days on either side of the switch, leaving "
        f"{int(y24['days'])}. With so few days, it would reliably notice an effect (8 times out of 10) only if the "
        f"effect were {fmt(det24, 1)} minutes or more; spring 2026 can notice one as small as {fmt(det, 1)}. "
        f"Pooling spring 2024 with spring 2026 gives {ci(both)}."
    )
    f, sp, sd = se.get("fake_switches") or {}, sc["speed_spread"], sc["speed_distance"]
    check = get("switch_check_under_5_knots_outside", rule=False)
    rows = [("Spring 2026, Chesapeake (main result)", get("estimate")),
            ("Spring 2026, without the 5-knot rule", get("estimate", rule=False)),
            ("Fall 2025 and spring 2026, pooled", get("estimate", "pooled")),
            ("Fall 2025, with the season's rules", get("estimate", "on_switch")),
            ("Spring 2024 alone (extension)", get("estimate", "april_may_2024")),
            ("Spring 2024 and spring 2026, pooled (extension)", get("estimate", "april_may_both_years")),
            ("New York, spring 2026", get("other_port", zone="NYNJ"),
             get("other_port_no_position_jumps", zone="NYNJ")),
            ("Delaware Bay, spring 2026", get("other_port", zone="DELB")),
            ("Morehead City, spring 2026", get("other_port", zone="MORE"))]  # fmt: skip
    lines = [
        "## The season result",
        "",
        f"The plan was amended before April was opened ([DESIGN.md](DESIGN.md), commit `{se['amendment_commit'][:7]}`) "
        "to add the switch-off on May 1, 2026. One rule in it, leaving out ships under 5 knots outside the zone "
        "(waiting offshore), was chosen after the November result was seen, so the unseen April-May window carries "
        "the main result.",
        "",
        f"- **Smallest detectable effect, April-May 2026:** {fmt(det, 1)} minutes per 20 nm, found 80% of the time "
        "([season gate](docs/season_gate.md), from rule-off days only). DESIGN.md's limits: 12 or less, continue; 12 "
        f"to 20, continue and also add April and May 2024; above 20, description only. {fmt(det, 1)} falls under the "
        f"12-to-20 limit, so: **{branch(det)}**.",
        f"- **Days around May 1, 2026 left out: {mw['days_left_out']}** of {mw['days_in_window']} "
        f"({mw['slow_zone_days_left_out']} slow-zone days, {len(mw['days_under_3_crossings'])} days with under 3 "
        "crossings). What is left out near the switch is crossings, not days: "
        f"{mw['left_out_within_6_hours_of_switch']} "
        f"within 6 hours of it. With {mw['left_out_at_data_edge']} cut short by the edge of the data and "
        f"{mw['left_out_under_5_knots_outside']} under 5 knots outside, that leaves {fmt(mw['crossings_used'])} of "
        f"{fmt(mw['crossings_cargo'])} cargo crossings.",
        "",
        "Fall 2025 is the switch-on, October 1 to November 8, 2025; spring is April and May, around the switch-off on "
        'May 1. Fall 2025 appears twice: "as first published" (below, under the first window) is the original '
        "estimate, made before this season's analysis, and \"with the season's rules\" is the same switch-on "
        "measured again after leaving out ships crawling or waiting offshore and trips cut short by the edge of the "
        "data, as every other season result does.",
        "",
        "| Estimate | Extra minutes per 20 nm (95% interval) |",
        "|---|---|",
        *[
            f"| {n} | {ci(r[0])}"
            + (f"; {ci(r[1])} without its one position jump" if len(r) > 1 and r[1] else "")
            + " |"
            for n, *r in rows
            if r[0] is not None
        ],  # fmt: skip
        "",
        "- **The two switches** are single events shared by every port: anything else that changed on November 1 or "
        "May 1 would look the same.",
        f"- **The 5-knot rule** didn't change who was left out at the switch. {check['note']}; adjusted for "
        f"the same things as the estimate, the change is {ci(check)} percentage points.",
        *(
            [
                f"- **Fake switches** in winter, when the rule never changes: {f['fakes']} of them ranged from "
                f"{fmt(f['effect_min'], 1)} to {fmt(f['effect_max'], 1)}; "
                f"{f['share_at_least_as_large_as_real']:.0%} were "
                "as large as the real one."
            ]
            if f
            else []
        ),  # fmt: skip
        f"- **Speeds:** {sp['share_over_10_on']:.0%} of inside-zone cargo miles were above 10 knots in April, "
        f"{sp['share_over_10_off']:.0%} in May; the inside band averaged {fmt(sd['inside_knots_on'], 1)} and "
        f"{fmt(sd['inside_knots_off'], 1)} knots.",
        "",
        "Every season estimate, in plain words: [docs/results.md](docs/results.md). Crossings in the season "
        "data hold a position jump (over 60 knots in a band) and are flagged, not dropped; one is in New York's "
        "estimate, published as is, with the estimate without it beside it.",
        "",
        "![Season results](docs/img/season_all_results.png)",
        "",
        "![Speed spread, April against May](docs/img/season_speed_spread.png)",
        "",
        "## The first window (switch-on, November 2025)",
        "",
        "Published before the season amendment, and left as it was:",
        "",
    ]
    return answer, lines


def render(s: dict, e: dict, g1: dict, g2: dict, charts: dict, incidents: list[str], eng=None, season=None) -> str:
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
        *([season[0], ""] if season else []),
        *(season[1] if season else []),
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
        *(eng or []),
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
        "Season estimates: `docs/results/season_effects.json` (every estimate, both analyses: "
        "`docs/results/effects_all.csv`); season charts: `docs/results/season_charts.json`; season gate: "
        "`docs/season_gate.json`. Positions and crossings: `docs/results/summary.json`. Estimates and "
        "before-and-after numbers: "
        "`docs/results/effects.json`. Chart numbers: `docs/results/charts.json`. Gates: `docs/gate1.json`, "
        "`docs/gate2.json`. Season files: the load manifest, copied into `summary.json`. Engines and storage: "
        "`docs/engine_match.json`, `docs/results/engines.csv`, `docs/results/benchmark_results.csv`. All are written "
        "by the code; `make readme` rebuilds this file from them.",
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
    eng = engineering(
        s,
        pd.read_csv(res / "benchmark_results.csv"),
        pd.read_csv(res / "engines.csv"),
        json.loads((ROOT / "docs" / "engine_match.json").read_text()),
    )
    season = None
    gold = a.data / "gold"
    if (gold / "season_effects.json").exists() and (gold / "season_charts.json").exists():
        for f in ("season_effects.json", "season_effects.csv", "season_charts.json", "effects_all.csv",
                  "season_fake_switches.csv", "season_main_window.json"):  # fmt: skip
            if (gold / f).exists():
                shutil.copy(gold / f, res / f)
        season = season_lines(
            json.loads((res / "season_effects.json").read_text()),
            json.loads((res / "season_charts.json").read_text()),
            json.loads((ROOT / "docs" / "season_gate.json").read_text()),
            json.loads((res / "season_main_window.json").read_text()),
        )
    text = render(s, e, g1, g2, charts, incidents(ROOT / "docs" / "incidents.md"), eng, season)
    (ROOT / "README.md").write_text(text)
    print("README.md written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

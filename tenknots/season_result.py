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
import json
from pathlib import Path

import pandas as pd

from tenknots import crossings, inference

ROOT = Path(__file__).resolve().parents[1]
WINDOWS_DIR = ROOT / "data" / "silver_windows"
CALENDAR = ROOT / "docs" / "results" / "slow_zone_calendar.csv"
OUTCOME = "elapsed_minutes_per_20nm"
OUTSIDE_SLOW_KNOTS = 5
EXTRA_PORTS = ["NYNJ", "DELB", "MORE"]
SPECS = {"main": ("off_switch",), "pooled": ("on_switch", "off_switch"), "on_switch": ("on_switch",)}


def slow_days(zone: str) -> list:
    c = pd.read_csv(CALENDAR, parse_dates=["local_date"])
    return sorted(c[(c.zone_id == zone) & (c.status == "excluded")].local_date.dt.date)


def load(windows, zone: str = "CHES", group: str = "cargo", rule_off_only: bool = True) -> pd.DataFrame:
    """Crossings for the windows. Rule-on rows only after the amendment is committed and pushed."""
    if not rule_off_only:
        crossings.amendment_commit()
    parts = []
    for w in windows:
        path = WINDOWS_DIR / w / "fct_zone_crossing" / f"zone_id={zone}"
        x = pd.read_parquet(path, filters=[("rule_on", "==", False)] if rule_off_only else None)
        a, b = (pd.Timestamp(d).date() for d in inference.WINDOWS[w])
        assert x.local_date.between(a, b).all(), f"{w}: a crossing dated outside the window"
        parts.append(x[x.ship_group == group])
    x = pd.concat(parts, ignore_index=True)
    if rule_off_only:
        assert not x.rule_on.any()
    return x


def outside_slow(x: pd.DataFrame) -> pd.Series:
    return 1200 / x[f"out_{OUTCOME}"] < OUTSIDE_SLOW_KNOTS


def keep(x: pd.DataFrame, slow_rule: bool = True) -> pd.DataFrame:
    m = ~inference.slow_crawl(x) & ~x["at_data_edge"]
    if slow_rule:
        m &= ~outside_slow(x)
    return x[m]


def gates() -> dict:
    """Detectable effect for each specification, from rule-off rows only. Noise numbers only."""
    out = {}
    for spec, windows in SPECS.items():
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
    }
    lines = [
        "# Season gate: rule-off rows only",
        "",
        "Written by `python -m tenknots.season_result --gate`. Chesapeake cargo. Rule-off days only (October and "
        "May), read through a filter that never loads a rule-on row. Noise numbers only: no rule-on result exists "
        "yet.",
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


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--gate", action="store_true", help="rule-off noise numbers only")
    a = p.parse_args(argv)
    if a.gate:
        write_gate(gates())
        return 0
    raise SystemExit("the full season result is added after the amendment")


if __name__ == "__main__":
    raise SystemExit(main())

"""Crossings for each analysis window in one run, all four ports (local Spark).

    python -m tenknots.windows             # data/silver_windows/<window>/
    python -m tenknots.windows --report    # docs/window_crossings.md: counts only

Each window is built in one run, loading up to 7 extra days on each side where data exists, and keeps only
crossings dated inside the window. So the only data edges are far outside the window; a crossing that still
touches one is flagged `at_data_edge` and left out of the season estimate (DESIGN.md amendment).

Rule-on rows are saved and never summarized here. The report gives row counts, nothing else.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from tenknots import inference

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "silver_windows"
ZONES = "CHES,NYNJ,DELB,MORE"
PAD_DAYS = 7
# The 2024 extension: Chesapeake only, with the switch times of the 2023-24 season.
ZONES_FOR = {"off_switch_2024": "CHES"}
SWITCH_YEARS = {"off_switch_2024": -2}


def out_dir(variant: str = "main") -> Path:
    return OUT if variant == "main" else OUT.with_name(f"silver_windows_{variant}")


def run(windows: list[str], force: bool = False, variant: str = "main") -> None:
    for w in windows:
        dest = out_dir(variant) / w
        if not force and any((dest / "speed_profile").glob("*/*.parquet")):  # written last
            print(f"{w} already done", flush=True)
            continue
        start, end = inference.WINDOWS[w]
        cmd = [sys.executable, "-m", "tenknots.crossings", "--start", start, "--end", end,
               "--zones", ZONES_FOR.get(w, ZONES), "--switch-years", str(SWITCH_YEARS.get(w, 0)),
               "--include-rule-on", "--pad-days", str(PAD_DAYS), "--variant", variant, "--out", str(dest)]  # fmt: skip
        print(f"{w}: {' '.join(cmd[1:])}", flush=True)
        subprocess.run(cmd, check=True, cwd=ROOT)


def report() -> None:
    import duckdb

    rows = []
    for w in inference.WINDOWS:
        files = sorted((OUT / w).glob("fct_zone_crossing/*/*.parquet"))
        if not files:
            continue
        names = ", ".join(f"'{f.as_posix()}'" for f in files)
        df = duckdb.sql(f"""
            SELECT zone_id, count(*) AS crossings, count(*) FILTER (WHERE ship_group = 'cargo') AS cargo,
                   count(*) FILTER (WHERE at_data_edge) AS at_edge,
                   CAST(min(local_date) AS DATE) AS first_day, CAST(max(local_date) AS DATE) AS last_day
            FROM read_parquet([{names}], hive_partitioning = true) GROUP BY 1 ORDER BY 1""").df()
        rows += [(w, r) for r in df.itertuples()]
    lines = [
        "# Window crossings",
        "",
        "Written by `python -m tenknots.windows --report`. Local Spark, the same `sql/crossings.sql`, each "
        f"window in one run with up to {PAD_DAYS} extra days loaded on each side where data exists. Only crossings "
        "dated inside the window are kept.",
        "",
        "Counts only: rule-on rows are saved in `data/silver_windows/` and read only by the season estimate, after "
        "the DESIGN.md amendment is committed and pushed.",
        "",
        "| Window | Port | Crossings | Cargo | At a data edge | First day | Last day |",
        "|---|---|---|---|---|---|---|",
        *[
            f"| {w} | {r.zone_id} | {r.crossings:,} | {r.cargo:,} | {r.at_edge} | "
            f"{str(r.first_day)[:10]} | {str(r.last_day)[:10]} |"
            for w, r in rows
        ],  # fmt: skip
        "",
    ]
    (ROOT / "docs" / "window_crossings.md").write_text("\n".join(lines))
    print("\n".join(lines))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--windows", default="on_switch,off_switch", help=f"any of {', '.join(inference.WINDOWS)}")
    p.add_argument("--report", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--variant", default="main", help="band edges for a secondary result (see tenknots.crossings)")
    a = p.parse_args(argv)
    if a.report:
        report()
    else:
        run(a.windows.split(","), a.force, a.variant)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

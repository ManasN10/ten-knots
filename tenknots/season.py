"""Crossings for the whole season, all four ports, one month at a time (local Spark).

    python -m tenknots.season                 # Oct 2025 to May 2026 into data/silver_season/<YYYY-MM>/
    python -m tenknots.season --report        # docs/season_crossings.md: counts only

Rule-on rows are saved, because the season analysis needs them later, but this module never summarizes
speeds. DESIGN.md covers only the first window (Chesapeake, Oct 1 to Nov 8); other ports and months stay
unread until an amendment to it is committed and pushed. The report gives row counts per port, nothing else.
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "silver_season"
ZONES = "CHES,NYNJ,DELB,MORE"
MONTHS = ["2025-10", "2025-11", "2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05"]


def month_range(m: str) -> tuple[dt.date, dt.date]:
    y, mo = map(int, m.split("-"))
    first = dt.date(y, mo, 1)
    nxt = dt.date(y + mo // 12, mo % 12 + 1, 1)
    return first, nxt - dt.timedelta(days=1)


def run(months: list[str], force: bool = False) -> None:
    for m in months:
        dest = OUT / m
        if not force and (dest / "fct_zone_crossing" / "_SUCCESS").exists():
            print(f"{m} already done", flush=True)
            continue
        start, end = month_range(m)
        cmd = [sys.executable, "-m", "tenknots.crossings", "--start", str(start), "--end", str(end),
               "--zones", ZONES, "--include-rule-on", "--out", str(dest)]  # fmt: skip
        print(f"{m}: {' '.join(cmd[1:])}", flush=True)
        subprocess.run(cmd, check=True, cwd=ROOT)


KEY = ["zone_id", "mmsi", "started_at"]


def drop_cut_copies(x: pd.DataFrame) -> pd.DataFrame:
    """A ship in the corridor across a month boundary is cut short at the edge of one month's data and appears
    whole in the next month's run: same port, ship and start. Keep one copy: the one not at a data edge, else
    the longest."""
    x = x.assign(_ended=pd.to_datetime(x["ended_at"], utc=True))
    x = x.sort_values(KEY + ["at_data_edge", "_ended"], ascending=[True, True, True, True, False])
    return x.drop_duplicates(KEY, keep="first").drop(columns="_ended")


def dedupe() -> int:
    """Rewrite the month files so each crossing appears once across the season. Returns rows dropped."""
    files = sorted(OUT.glob("*/fct_zone_crossing/zone_id=*/*.parquet"))
    parts = []
    for f in files:
        x = pd.read_parquet(f)
        parts.append(x.assign(zone_id=f.parent.name.split("=")[1], _file=str(f)))
    allx = pd.concat(parts, ignore_index=True)
    keep = drop_cut_copies(allx)
    dropped = len(allx) - len(keep)
    for f, g in allx.groupby("_file"):
        k = keep[keep._file == f]
        if len(k) < len(g):
            k.drop(columns=["_file", "zone_id"]).to_parquet(f, index=False)
    return dropped


def report() -> None:
    import duckdb

    files = sorted(OUT.glob("*/fct_zone_crossing/*/*.parquet"))
    if not files:
        raise SystemExit("no season output yet")
    names = ", ".join(f"'{f.as_posix()}'" for f in files)
    df = duckdb.sql(f"""
        SELECT zone_id, count(*) AS crossings, count(*) FILTER (WHERE ship_group = 'cargo') AS cargo,
               count(DISTINCT mmsi) AS ships
        FROM read_parquet([{names}], hive_partitioning = true) GROUP BY 1 ORDER BY 1""").df()
    months = sorted({f.parts[-4] for f in files})
    lines = [
        "# Season crossings",
        "",
        "Written by `python -m tenknots.season --report`. Local Spark, the same `sql/crossings.sql`, one month "
        f"at a time ({months[0]} to {months[-1]}, {len(months)} months), four ports.",
        "",
        "Counts only. Rule-on rows are saved in `data/silver_season/` and stay unread: DESIGN.md covers only "
        "Chesapeake, October 1 to November 8, 2025, and the season analysis needs an amendment committed first.",
        "",
        "| Port | Crossings | Cargo crossings | Ships |",
        "|---|---|---|---|",
        *[f"| {r.zone_id} | {r.crossings:,} | {r.cargo:,} | {r.ships:,} |" for r in df.itertuples()],
        f"| All | {df.crossings.sum():,} | {df.cargo.sum():,} | |",
        "",
    ]
    (ROOT / "docs" / "season_crossings.md").write_text("\n".join(lines))
    print("\n".join(lines))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--months", default=",".join(MONTHS))
    p.add_argument("--report", action="store_true")
    p.add_argument("--force", action="store_true", help="rebuild months that already exist (new days loaded)")
    a = p.parse_args(argv)
    if a.report:
        report()
    else:
        run(a.months.split(","), a.force)
        print(f"dropped {dedupe()} cut copies of crossings that span a month boundary", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

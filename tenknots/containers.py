"""Container ships, inferred from where they dock (piece 4, step 4).

    python -m tenknots.containers              # data/container_ships.csv (MMSIs; not in the repo)
    python -m tenknots.containers --sample 30  # 30 labelled ships with names, for a hand check (private file)

A cargo ship (codes 70-79) is called a container ship if it sat inside one of the Hampton Roads container
terminal boxes (data_ref/container_terminals.csv), under 0.5 knots, for at least 2 hours in one stay during
the season. A stay is a run of such positions with no gap over 30 minutes. Uses positions only: no outcome.
Names are written only to the private hand-check file, never to the repo.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TERMINALS = ROOT / "data_ref" / "container_terminals.csv"
OUT = ROOT / "data" / "container_ships.csv"  # MMSIs identify ships: kept out of the repo
MIN_STAY_MINUTES = 120


def label(data: Path) -> pd.DataFrame:
    t = pd.read_csv(TERMINALS)
    inside = " OR ".join(
        f"(latitude BETWEEN {r.south} AND {r.north} AND longitude BETWEEN {r.west} AND {r.east})"
        for r in t.itertuples()
    )
    files = sorted((data / "bronze").glob("date=*/part-0.parquet"))
    files = [f for f in files if "2025-10-01" <= f.parent.name[5:] <= "2026-05-31"]
    names = ", ".join(f"'{f.as_posix()}'" for f in files)
    return duckdb.sql(f"""
        WITH p AS (
            SELECT DISTINCT mmsi, date_trunc('minute', base_date_time) AS t
            FROM read_parquet([{names}])
            WHERE vessel_type BETWEEN 70 AND 79 AND sog < 0.5 AND ({inside})),
        g AS (
            SELECT mmsi, t, SUM(CASE WHEN t - prev > INTERVAL 30 MINUTES OR prev IS NULL THEN 1 ELSE 0 END)
                       OVER (PARTITION BY mmsi ORDER BY t) AS stay
            FROM (SELECT mmsi, t, LAG(t) OVER (PARTITION BY mmsi ORDER BY t) AS prev FROM p)),
        s AS (SELECT mmsi, stay, epoch(max(t) - min(t)) / 60 AS minutes FROM g GROUP BY ALL)
        SELECT mmsi, count(*) FILTER (WHERE minutes >= {MIN_STAY_MINUTES}) AS stays, max(minutes) AS longest_minutes
        FROM s GROUP BY mmsi HAVING stays > 0 ORDER BY mmsi""").df()


def sample(data: Path, ships: pd.DataFrame, n: int, out: Path) -> None:
    pick = ships.sample(n=min(n, len(ships)), random_state=7).mmsi.tolist()
    f = sorted((data / "bronze").glob("date=*/part-0.parquet"))
    names = ", ".join(f"'{p.as_posix()}'" for p in f if "2025-10-01" <= p.parent.name[5:] <= "2026-05-31")
    df = duckdb.sql(f"""
        SELECT mmsi, mode(vessel_name) AS name, mode(vessel_type) AS code, max(length) AS length
        FROM read_parquet([{names}]) WHERE mmsi IN ({", ".join(map(str, pick))}) GROUP BY mmsi ORDER BY mmsi""").df()
    df["container_by_name"] = ""
    df.to_csv(out, index=False)
    print(f"wrote {len(df)} ships to {out}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--sample", type=int)
    p.add_argument("--private", type=Path, default=ROOT.parent / "ten-knots-private" / "container_check.csv")
    a = p.parse_args(argv)
    ships = label(a.data)
    ships[["mmsi", "stays", "longest_minutes"]].to_csv(OUT, index=False)
    print(f"{len(ships)} cargo ships labelled container ships; data/container_ships.csv")
    if a.sample:
        sample(a.data, ships, a.sample, a.private)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

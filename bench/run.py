"""Run the storage benchmark: every query on every layout, in random order, each in a fresh Spark process.

    python -m bench.run --start 2026-01-01 --end 2026-01-30          # all runs
    python -m bench.run --one Q1 C 0 --start ... --end ...           # one run (used internally)

Q1  one port's corridor (Chesapeake), one day
Q2  one port's corridor, every day
Q3  one ship, every day
Q4  the full crossing job, all four ports
S1, S2  skew: a per-cell window function on layout C after a plain repartition by cell (S1) or a range
        repartition (S2)

The query text is the same for every layout. The H3 cell list narrows the search; exact distance and the
COLREGS side decide who is inside. Spark event logs go to data/bench/logs/, query plans to data/bench/plans/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "bench"
LAYOUTS = ("A", "B", "C")
REPS = {"Q1": 5, "Q2": 5, "Q3": 5, "Q4": 3, "S1": 3, "S2": 3}
CORRIDOR_NM = 35.0


def corridor_cells(zone: str = "CHES") -> list[int]:
    """Resolution-5 H3 cells touching the corridor's 35-mile circle (plus one ring, so edges are covered)."""
    import h3
    import pandas as pd

    from tenknots.crossings import ZONES

    z = pd.read_csv(ZONES).set_index("zone_id").loc[zone]
    pts = []
    for k in range(72):
        b = 2 * math.pi * k / 72
        pts.append((z.lat0 + CORRIDOR_NM / 60 * math.cos(b),
                    z.lon0 + CORRIDOR_NM / 60 * math.sin(b) / math.cos(math.radians(z.lat0))))  # fmt: skip
    cells = set(h3.polygon_to_cells(h3.LatLngPoly(pts), 5))
    cells |= {n for c in list(cells) for n in h3.grid_disk(c, 1)}
    return sorted(h3.str_to_int(c) for c in cells)


def params(start: dt.date, end: dt.date) -> dict:
    """Fixed inputs for every run: the corridor cells, the ship for Q3, the day for Q1."""
    path = BENCH / "params.json"
    if path.exists():
        p = json.loads(path.read_text())
        if p["start"] == str(start) and p["end"] == str(end):
            return p
    import duckdb

    first = ROOT / "data" / "bronze_national" / f"date={start}" / "part-0.parquet"
    ship = duckdb.execute(
        f"SELECT mmsi FROM read_parquet('{first}') GROUP BY mmsi ORDER BY count(*) DESC, mmsi LIMIT 1"
    ).fetchall()[0][0]
    p = {"start": str(start), "end": str(end), "q1_day": str(start), "ship": int(ship), "cells": corridor_cells()}
    BENCH.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(p))
    return p


def corridor_sql(table: str, cells: list[int], day: str | None) -> str:
    import pandas as pd

    from tenknots.crossings import ZONES

    z = pd.read_csv(ZONES).set_index("zone_id").loc["CHES"]
    dlat, dlon = CORRIDOR_NM / 60, CORRIDOR_NM / 60 / math.cos(math.radians(z.lat0))
    when = f"AND date = DATE'{day}'" if day else ""
    return f"""
        SELECT * FROM {table}
        WHERE h3_5 IN ({", ".join(map(str, cells))}) {when}
          AND latitude BETWEEN {z.lat0 - dlat} AND {z.lat0 + dlat}
          AND longitude BETWEEN {z.lon0 - dlon} AND {z.lon0 + dlon}
          AND 2 * 3440.065 * ASIN(SQRT(POWER(SIN(RADIANS(latitude - {z.lat0}) / 2), 2)
              + COS(RADIANS({z.lat0})) * COS(RADIANS(latitude))
              * POWER(SIN(RADIANS(longitude - ({z.lon0})) / 2), 2))) <= {CORRIDOR_NM}
          AND ({z.lat_b} - {z.lat_a}) * (longitude - ({z.lon_a}))
              - ({z.lon_b} - ({z.lon_a})) * (latitude - {z.lat_a}) > 0
    """


SLEPT = 75  # exit code of a run the machine slept through


def slept(clock0: float, steady0: float, clock1: float, steady1: float, tolerance: float = 5.0) -> bool:
    """True if the machine slept between the two readings. The wall clock (time.time) keeps counting
    through sleep; macOS's steady clock (time.perf_counter) stops. A run that slept has Spark timings
    (taken from the wall clock) that include the sleep, so it can't be used."""
    return (clock1 - clock0) - (steady1 - steady0) > tolerance


def one_run(query: str, layout: str, rep: int, start: dt.date, end: dt.date) -> None:
    from tenknots import crossings

    clock0, steady0 = time.time(), time.perf_counter()

    p = params(start, end)
    tag = f"{query}_{layout}_{rep}"
    logs = BENCH / "logs" / tag
    shutil.rmtree(logs, ignore_errors=True)
    logs.mkdir(parents=True)
    os.environ["SPARK_SHUFFLE_PARTITIONS"] = os.environ.get("SPARK_SHUFFLE_PARTITIONS", "32")
    from pyspark.sql import SparkSession

    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)

    spark = (
        SparkSession.builder.master(os.environ.get("SPARK_MASTER", "local[*]"))
        .appName(f"bench-{tag}")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "6g"))
        .config("spark.sql.shuffle.partitions", os.environ["SPARK_SHUFFLE_PARTITIONS"])
        .config("spark.eventLog.enabled", "true")
        .config("spark.eventLog.dir", logs.as_uri())
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    base = BENCH / "layouts" / layout
    spark.read.parquet(str(base)).where(f"date BETWEEN DATE'{start}' AND DATE'{end}'").createOrReplaceTempView(
        "positions"
    )

    if query in ("Q1", "Q2"):
        df = spark.sql(corridor_sql("positions", p["cells"], p["q1_day"] if query == "Q1" else None))
    elif query == "Q3":
        df = spark.sql(f"SELECT * FROM positions WHERE mmsi = {p['ship']}")
    elif query == "Q4":
        paths = [str(base / f"date={d}") for d in days if (base / f"date={d}").exists()]
        fct, _, _ = crossings.build(spark, ROOT / "data", start, end, ["CHES", "NYNJ", "DELB", "MORE"], False,
                                    paths=paths, cache=False)  # fmt: skip
        df = fct
    elif query in ("S1", "S2"):
        src = spark.table("positions")
        src = src.repartition(64, "h3_5") if query == "S1" else src.repartitionByRange(64, "h3_5")
        src.createOrReplaceTempView("by_cell")
        df = spark.sql("""SELECT h3_5, mmsi, base_date_time,
                          ROW_NUMBER() OVER (PARTITION BY h3_5 ORDER BY base_date_time) AS rn FROM by_cell""")
    else:
        raise SystemExit(f"unknown query {query}")

    plans = BENCH / "plans"
    plans.mkdir(parents=True, exist_ok=True)
    plan = plans / f"{query}_{layout}.txt"
    if not plan.exists():
        plan.write_text(df._jdf.queryExecution().toString())
    t0 = time.perf_counter()
    df.write.format("noop").mode("overwrite").save()
    seconds = time.perf_counter() - t0
    spark.stop()
    if slept(clock0, steady0, time.time(), time.perf_counter()):
        shutil.rmtree(BENCH / "slept" / f"{tag}_{int(time.time())}", ignore_errors=True)
        (BENCH / "slept").mkdir(parents=True, exist_ok=True)
        logs.rename(BENCH / "slept" / f"{tag}_{int(time.time())}")
        raise SystemExit(SLEPT)
    (logs / "wall_seconds.txt").write_text(f"{seconds:.3f}\n")


def plan_runs(queries, layouts, seed: int = 11) -> list[tuple[str, str, int]]:
    runs = [(q, lay, r) for q in queries for lay in layouts for r in range(REPS[q])]
    random.Random(seed).shuffle(runs)
    return runs


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=dt.date.fromisoformat, default=dt.date(2026, 1, 1))
    p.add_argument("--end", type=dt.date.fromisoformat, default=dt.date(2026, 1, 30))
    p.add_argument("--queries", default="Q1,Q2,Q3,Q4,S1,S2")
    p.add_argument("--reps", type=int, help="override repetitions (for a quick test)")
    p.add_argument("--one", nargs=3, metavar=("QUERY", "LAYOUT", "REP"))
    a = p.parse_args(argv)
    if a.one:
        one_run(a.one[0], a.one[1], int(a.one[2]), a.start, a.end)
        return 0
    params(a.start, a.end)
    queries = a.queries.split(",")
    if a.reps:
        REPS.update({q: a.reps for q in queries})
    runs = [r for r in plan_runs(queries, LAYOUTS) if not (r[0].startswith("S") and r[1] != "C")]
    for i, (q, lay, rep) in enumerate(runs, 1):
        if (BENCH / "logs" / f"{q}_{lay}_{rep}" / "wall_seconds.txt").exists():
            continue  # safe to rerun: finished runs are kept
        cmd = [
            sys.executable,
            "-m",
            "bench.run",
            "--one",
            q,
            lay,
            str(rep),
            "--start",
            str(a.start),
            "--end",
            str(a.end),
        ]
        print(f"[{i}/{len(runs)}] {q} {lay} rep {rep}", flush=True)
        for _ in range(3):
            done = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if done.returncode != SLEPT:
                break
            print("  the machine slept during the run: set aside in data/bench/slept/, running it again", flush=True)
        if done.returncode:
            raise SystemExit(f"{q} {lay} rep {rep} failed (exit {done.returncode})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

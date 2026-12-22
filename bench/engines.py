"""DuckDB against Spark on the regional load: read daily CSV (zstd), keep the East Coast box, write Parquet.

    python -m bench.engines --days 1,5,30

Same machine, same input files (re-downloaded to data/bench/raw/ and checked against the manifest's sha256),
same output: Parquet with zstd, one folder per date, rows ordered by ship and time. Each engine runs in a
fresh process. Times are for the job itself; Spark's start-up time is recorded separately.
Writes data/bench/engines.csv, which `make bench` puts in docs/benchmark.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

from tenknots import load

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "bench"
RAW = BENCH / "raw"
FIRST = dt.date(2026, 1, 1)
SPARK_SCHEMA = (
    "mmsi BIGINT, base_date_time TIMESTAMP, longitude DOUBLE, latitude DOUBLE, sog DOUBLE, cog DOUBLE, "
    "heading INT, vessel_name STRING, imo STRING, call_sign STRING, vessel_type INT, status INT, length INT, "
    "width INT, draft DOUBLE, cargo INT, transceiver STRING"
)


def fetch(n: int) -> list[Path]:
    """Download the first n days of the national range again, and check them against the manifest."""
    manifest = load.read_manifest(ROOT / "data")
    RAW.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(n):
        day = FIRST + dt.timedelta(days=i)
        url = load.url_for(day, load.BASE_URL)
        dest = RAW / Path(url).name
        if not dest.exists():
            load.download(url, dest, load.MIN_BYTES)
        want = manifest[day.isoformat()].get("sha256")
        if want and load.sha256(dest) != want:
            raise SystemExit(f"{dest.name}: sha256 differs from the manifest")
        out.append(dest)
    return out


def duck_job(files: list[Path], dest: Path) -> int:
    import duckdb

    (lat0, lat1), (lon0, lon1) = load.REGION["lat"], load.REGION["lon"]
    con = duckdb.connect()
    con.sql("SET TimeZone = 'UTC'")
    names = ", ".join(f"'{f.as_posix()}'" for f in files)
    con.sql(f"""
        COPY (
          SELECT mmsi, base_date_time AT TIME ZONE 'UTC' AS base_date_time, * EXCLUDE (mmsi, base_date_time),
                 CAST(base_date_time AS DATE) AS date
          FROM read_csv([{names}], header = true, columns = {load.COLUMNS})
          WHERE latitude BETWEEN {lat0} AND {lat1} AND longitude BETWEEN {lon0} AND {lon1}
          ORDER BY date, mmsi, base_date_time
        ) TO '{dest.as_posix()}' (FORMAT parquet, COMPRESSION zstd, PARTITION_BY (date))""")
    return con.execute(f"SELECT count(*) FROM read_parquet('{dest.as_posix()}/*/*.parquet')").fetchall()[0][0]


def spark_job(files: list[Path], dest: Path) -> tuple[int, float]:
    from pyspark.sql import functions as F

    from tenknots.crossings import spark_session

    t0 = time.perf_counter()
    spark = spark_session("bench-engines")
    startup = time.perf_counter() - t0
    (lat0, lat1), (lon0, lon1) = load.REGION["lat"], load.REGION["lon"]
    df = (
        spark.read.schema(SPARK_SCHEMA)
        .option("header", "true")
        .csv([str(f) for f in files])
        .where(F.col("latitude").between(lat0, lat1) & F.col("longitude").between(lon0, lon1))
        .withColumn("date", F.to_date("base_date_time"))
    )
    df.repartition("date").sortWithinPartitions("date", "mmsi", "base_date_time").write.mode("overwrite").option(
        "compression", "zstd"
    ).partitionBy("date").parquet(str(dest))
    n = spark.read.parquet(str(dest)).count()
    spark.stop()
    return n, startup


def one(engine: str, n: int) -> None:
    files = sorted(RAW.glob("*.csv.zst"))[:n]
    dest = BENCH / "engines" / f"{engine}_{n}"
    shutil.rmtree(dest, ignore_errors=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    if engine == "duckdb":
        rows, startup = duck_job(files, dest), 0.0
    else:
        rows, startup = spark_job(files, dest)
    seconds = time.perf_counter() - t0 - startup
    print(json.dumps({"engine": engine, "days": n, "rows": rows, "seconds": seconds, "startup": startup}))
    shutil.rmtree(dest, ignore_errors=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", default="1,5,30")
    p.add_argument("--one", nargs=2, metavar=("ENGINE", "DAYS"))
    a = p.parse_args(argv)
    if a.one:
        one(a.one[0], int(a.one[1]))
        return 0
    sizes = [int(x) for x in a.days.split(",")]
    fetch(max(sizes))
    results = []
    for n in sizes:
        for engine in ("duckdb", "spark"):
            cmd = [sys.executable, "-m", "bench.engines", "--one", engine, str(n)]
            out = subprocess.run(cmd, check=True, cwd=ROOT, capture_output=True, text=True).stdout
            results.append(json.loads(out.strip().splitlines()[-1]))
            print(results[-1], flush=True)
    r = pd.DataFrame(results)
    w = r.pivot(index="days", columns="engine", values="seconds")
    rows = r.pivot(index="days", columns="engine", values="rows")
    if not (rows["duckdb"] == rows["spark"]).all():
        raise SystemExit(f"row counts differ between engines:\n{rows}")
    t = pd.DataFrame({"days": w.index, "duckdb_seconds": w["duckdb"].values, "spark_seconds": w["spark"].values,
                      "rows_kept": rows["duckdb"].values})  # fmt: skip
    t["spark_startup_seconds"] = r[r.engine == "spark"].set_index("days").loc[w.index, "startup"].values
    t.to_csv(BENCH / "engines.csv", index=False)
    wins = t[t.spark_seconds < t.duckdb_seconds]
    note = (
        f"Spark is faster from {int(wins.days.min())} days on, on this laptop."
        if len(wins)
        else f"Spark never wins here: DuckDB is faster at every size up to {int(t.days.max())} days on one laptop "
        "(Spark's start-up time not counted). Spark was used for the crossing job because the same SQL then runs "
        "unchanged on a cluster when the data outgrows one machine; on one machine at this size it is not needed."
    )
    (BENCH / "engines_note.md").write_text(note + "\n")
    print(t.to_string(index=False))
    print(note)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

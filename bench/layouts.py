"""Write the three storage layouts of the national copy. Same rows, Parquet + zstd; only the order changes.

    python -m bench.layouts --start 2026-01-01 --end 2026-01-30

A: partitioned by date, rows in random order
B: partitioned by date, sorted by ship, then time
C: partitioned by date, sorted by H3 resolution-5 cell, then ship, then time

Each day of the national copy is about 80 MB, under the 128-256 MB file target, so each day is one file.
Row groups are kept small (ROW_GROUP_MB) so that min/max statistics inside a file can skip data.
"""

from __future__ import annotations

import argparse
import datetime as dt
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "bench" / "layouts"
ROW_GROUP_MB = 8
SORT = {
    "A": None,
    "B": ["mmsi", "base_date_time"],
    "C": ["h3_5", "mmsi", "base_date_time"],
}


def national_days(start: dt.date, end: dt.date) -> list[dt.date]:
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    return [d for d in days if (DATA / "bronze_national" / f"date={d}" / "part-0.parquet").exists()]


def write_layouts(start: dt.date, end: dt.date, layouts=("A", "B", "C")) -> None:
    from pyspark.sql import functions as F

    from tenknots.crossings import spark_session

    spark = spark_session("bench-layouts")
    spark.conf.set("parquet.block.size", str(ROW_GROUP_MB * 1024 * 1024))
    spark.conf.set("spark.sql.parquet.compression.codec", "zstd")
    for day in national_days(start, end):
        src = spark.read.parquet(str(DATA / "bronze_national" / f"date={day}" / "part-0.parquet"))
        for name in layouts:
            dest = OUT / name / f"date={day}"
            if (dest / "_SUCCESS").exists():
                continue
            df = src.repartition(1)
            df = (
                df.orderBy(F.rand(seed=day.toordinal())) if SORT[name] is None else df.sortWithinPartitions(*SORT[name])
            )
            tmp = dest.with_name(dest.name + ".tmp")
            shutil.rmtree(tmp, ignore_errors=True)
            df.coalesce(1).write.option("parquet.block.size", ROW_GROUP_MB * 1024 * 1024).parquet(str(tmp))
            shutil.rmtree(dest, ignore_errors=True)
            tmp.rename(dest)
            print(f"{name} {day} written", flush=True)
    spark.stop()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=dt.date.fromisoformat, default=dt.date(2026, 1, 1))
    p.add_argument("--end", type=dt.date.fromisoformat, default=dt.date(2026, 1, 30))
    a = p.parse_args(argv)
    write_layouts(a.start, a.end)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

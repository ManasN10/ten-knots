"""Turn regional ship positions into zone crossings with sql/crossings.sql.

    python -m tenknots.crossings --start 2025-10-01 --end 2025-11-08 --zones CHES

Writes, each partitioned by zone_id:
    data/silver/fct_zone_crossing/   one row per complete crossing
    data/silver/speed_histogram/     miles sailed by quarter-knot speed bin, per band
    data/silver/speed_profile/       miles and minutes by one-mile distance bin

The seal: by default only rows with rule_on = false are written, in all three tables. --include-rule-on
works only once DESIGN.md is committed, unchanged, and pushed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# On AWS Glue these files arrive next to the script, so their locations can be set from outside.
SQL = Path(os.environ.get("TENKNOTS_SQL", ROOT / "sql" / "crossings.sql"))
ZONES = Path(os.environ.get("TENKNOTS_ZONES", ROOT / "data_ref" / "zones.csv"))
PING_COLS = ["mmsi", "base_date_time", "longitude", "latitude", "sog", "length", "vessel_type"]

SHIP_GROUP = """CASE
  WHEN vessel_type BETWEEN 70 AND 79 THEN 'cargo'
  WHEN vessel_type BETWEEN 80 AND 89 THEN 'tanker'
  WHEN vessel_type IN (31, 32, 52) THEN 'tug'
  WHEN vessel_type = 30 THEN 'fishing'
  WHEN vessel_type BETWEEN 60 AND 69 THEN 'passenger'
  WHEN vessel_type IN (36, 37) THEN 'pleasure'
  WHEN vessel_type IN (35, 55) THEN 'government'
  ELSE 'other' END"""


class SealError(RuntimeError):
    pass


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False).stdout.strip()


def design_commit(repo: Path | None = None) -> str:
    """The commit hash of DESIGN.md, if it is committed, unchanged and pushed. Otherwise raise SealError."""
    repo = ROOT if repo is None else repo
    design = repo / "DESIGN.md"
    if not design.exists():
        raise SealError("DESIGN.md does not exist. Write and commit the design before opening rule-on data.")
    commit = _git(repo, "log", "-1", "--format=%H", "--", "DESIGN.md")
    if not commit:
        raise SealError("DESIGN.md is not committed. Commit and push it before opening rule-on data.")
    if _git(repo, "status", "--porcelain", "--", "DESIGN.md"):
        raise SealError("DESIGN.md has uncommitted changes. Commit and push them before opening rule-on data.")
    if not _git(repo, "branch", "-r", "--contains", commit):
        raise SealError(f"DESIGN.md commit {commit[:7]} is not pushed. Push it before opening rule-on data.")
    return commit


AMENDMENT = "**Amendment,"


def amendment_commit(repo: Path | None = None) -> str:
    """The commit of DESIGN.md if it holds the season amendment and is committed, unchanged and pushed.
    The season estimate reads April, May and other-port rule-on rows only after this passes."""
    repo = ROOT if repo is None else repo
    commit = design_commit(repo)
    if AMENDMENT not in _git(repo, "show", f"{commit}:DESIGN.md"):
        raise SealError("DESIGN.md has no season amendment. Commit and push it before opening season rule-on data.")
    return commit


def spark_session(app: str = "ten-knots"):
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)
    from pyspark.sql import SparkSession

    builder = SparkSession.builder
    master = os.environ.get("SPARK_MASTER", "local[*]")
    if master != "cluster":  # on AWS Glue the cluster is already set up
        builder = builder.master(master)
    return (
        builder.appName(app)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "6g"))
        .config("spark.sql.shuffle.partitions", os.environ.get("SPARK_SHUFFLE_PARTITIONS", "32"))
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        # Mark timestamps as UTC in the files (the default INT96 reads back without a time zone)
        .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )


def shift_years(ts: str, years: int) -> str:
    """'2025-11-01 04:00:00' moved by whole years. The switches are November 1 and May 1 at local midnight,
    04:00 UTC in every year, so only the year changes."""
    return f"{int(ts[:4]) + years}{ts[4:]}"


def zone_table(spark, zones: list[str], switch_years: int = 0):
    """zones.csv with times read as text and cast in Spark, as the tests do. switch_years moves the rule's
    switch times to another season (e.g. -2 for November 2023 to May 2024)."""
    import pandas as pd
    from pyspark.sql import functions as F

    z = pd.read_csv(ZONES, dtype={"on_utc": str, "off_utc": str}).drop(columns="line_status")
    z = z[z.zone_id.isin(zones)]
    for c in ["on_utc", "off_utc"]:
        z[c] = z[c].map(lambda s: shift_years(s, switch_years))
    if z.empty:
        raise SystemExit(f"no zones match {zones}")
    df = spark.createDataFrame(z)
    for c in ["on_utc", "off_utc"]:
        df = df.withColumn(c, F.to_timestamp(c, "yyyy-MM-dd HH:mm:ss"))
    return df


def bronze_paths(data: Path, start: dt.date, end: dt.date, pad_days: int = 1) -> list[str]:
    """Extra days on each side (where loaded), so crossings over midnight, or ships that stay in the corridor
    for days, aren't cut. Only crossings dated inside start..end are kept."""
    days = [
        start - dt.timedelta(days=pad_days) + dt.timedelta(days=i) for i in range((end - start).days + 1 + 2 * pad_days)
    ]
    paths = [data / "bronze" / f"date={d}" / "part-0.parquet" for d in days]
    return [str(p) for p in paths if p.exists()]


# Secondary results that change only band edges and minimum miles. The SQL stays in one file; these
# swap its constants at run time, and each swap must match exactly once.
VARIANTS = {
    "main": {},
    "wide_gap": {
        "WHEN nm >= 5 AND nm < 18 THEN 'inside'": "WHEN nm >= 5 AND nm < 15 THEN 'inside'",
        "WHEN nm >= 22 AND nm <= 35 THEN 'outside'": "WHEN nm >= 25 AND nm <= 35 THEN 'outside'",
        "WHERE in_nm >= 8 AND out_nm >= 8": "WHERE in_nm >= 6 AND out_nm >= 6",
    },
}


def sql_text(variant: str = "main") -> str:
    text = SQL.read_text()
    for old, new in VARIANTS[variant].items():
        if text.count(old) != 1:
            raise ValueError(f"variant {variant}: expected one match for {old!r}, found {text.count(old)}")
        text = text.replace(old, new)
    return text


def silver_dir(data: Path, variant: str = "main") -> Path:
    return data / ("silver" if variant == "main" else f"silver_{variant}")


def run_sql(spark, variant: str = "main") -> None:
    for q in sql_text(variant).split(";"):
        if re.sub(r"--.*", "", q).strip():
            spark.sql(q)


def edge_sql(paths: list[str], spark=None) -> str:
    """SQL for `at_data_edge`: the crossing's first or last position is within an hour of where the loaded
    data starts or stops, so the ship may have been in the corridor longer than the job can see (ships
    anchored for days). Such crossings are cut differently by runs over different date ranges."""
    days = sorted(re.findall(r"date=(\d{4}-\d\d-\d\d)", " ".join(paths)))
    if days:
        first = f"TIMESTAMP'{days[0]} 00:00:00'"
        last = f"TIMESTAMP'{dt.date.fromisoformat(days[-1]) + dt.timedelta(days=1)} 00:00:00'"
    else:
        lo, hi = spark.sql("SELECT MIN(base_date_time), MAX(base_date_time) FROM pings").first()
        first, last = f"TIMESTAMP'{lo:%Y-%m-%d %H:%M:%S}'", f"TIMESTAMP'{hi:%Y-%m-%d %H:%M:%S}'"
    return (f"(started_at < {first} + INTERVAL 60 MINUTES OR ended_at >= {last} - INTERVAL 60 MINUTES)"
            " AS at_data_edge")  # fmt: skip


def build(
    spark, data: Path, start: dt.date, end: dt.date, zones: list[str], include_rule_on: bool, variant="main",
    paths: list[str] | None = None, cache: bool = True, pad_days: int = 1, switch_years: int = 0,
):  # fmt: skip
    """Register the views and return the three output DataFrames. `paths` overrides the local bronze files."""
    paths = paths if paths is not None else bronze_paths(data, start, end, pad_days)
    if not paths:
        raise SystemExit(f"no bronze files for {start}..{end} in {data / 'bronze'}")
    spark.read.parquet(*paths).select(*PING_COLS).createOrReplaceTempView("pings")
    zone_table(spark, zones, switch_years).createOrReplaceTempView("dim_zone")
    run_sql(spark, variant)
    # Every output reads int_crossings; compute it once
    if cache:
        spark.catalog.clearCache()
        spark.sql("CACHE TABLE int_crossings")

    seal = "" if include_rule_on else "AND NOT rule_on"
    fct = spark.sql(f"""
        SELECT *, {SHIP_GROUP} AS ship_group, {edge_sql(paths, spark)}
        FROM fct_zone_crossing
        WHERE local_date BETWEEN DATE'{start}' AND DATE'{end}' {seal}""")
    fct.createOrReplaceTempView("kept_crossings")
    if cache:
        spark.sql("CACHE TABLE kept_crossings")

    # Ping steps of kept crossings only, counted the same way as fct_zone_crossing
    spark.sql("""
        SELECT c.zone_id, k.ship_group, k.rule_on, c.band, c.nm, c.sog, c.step_nm, c.step_min
        FROM int_crossings c
        JOIN kept_crossings k USING (zone_id, mmsi, crossing_no)
        WHERE c.is_new = 0 AND NOT c.is_stopped""").createOrReplaceTempView("kept_steps")

    histogram = spark.sql("""
        SELECT zone_id, ship_group, rule_on, band, FLOOR(sog * 4) / 4 AS speed_bin,
               SUM(step_nm) AS miles, COUNT(*) AS steps
        FROM kept_steps
        WHERE band IS NOT NULL
        GROUP BY ALL""")
    profile = spark.sql("""
        SELECT zone_id, ship_group, rule_on, CAST(CEIL(nm) AS INT) AS distance_bin,
               SUM(step_nm) AS miles, CAST(SUM(step_min) AS DOUBLE) AS minutes, COUNT(*) AS steps
        FROM kept_steps
        WHERE nm > 0 AND nm <= 35
        GROUP BY ALL""")
    return fct, histogram, profile


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=dt.date.fromisoformat, required=True)
    p.add_argument("--end", type=dt.date.fromisoformat, required=True)
    p.add_argument("--zones", default="CHES", help="comma-separated zone ids")
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--include-rule-on", action="store_true")
    p.add_argument("--variant", choices=sorted(VARIANTS), default="main", help="band edges for a secondary result")
    p.add_argument("--out", type=Path, help="output folder (default data/silver, or data/silver_<variant>)")
    p.add_argument("--pad-days", type=int, default=1, help="extra days loaded on each side, where they exist")
    p.add_argument("--switch-years", type=int, default=0, help="move the switch times by whole years (2024: -2)")
    a = p.parse_args(argv)

    if a.include_rule_on:
        try:
            commit = design_commit()
        except SealError as e:
            print(f"Refused: {e}", file=sys.stderr)
            return 3
        when = _git(ROOT, "log", "-1", "--format=%cI", commit)
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        print(f"Including rule-on rows at {now}. DESIGN.md commit {commit}, committed {when}, pushed.")
    else:
        print("Sealed: writing rule-off rows only.")

    zones = [z.strip() for z in a.zones.split(",") if z.strip()]
    spark = spark_session()
    fct, histogram, profile = build(
        spark,
        a.data,
        a.start,
        a.end,
        zones,
        a.include_rule_on,
        a.variant,
        pad_days=a.pad_days,
        switch_years=a.switch_years,
    )
    silver = a.out or silver_dir(a.data, a.variant)
    for name, df in [("fct_zone_crossing", fct), ("speed_histogram", histogram), ("speed_profile", profile)]:
        df.write.mode("overwrite").partitionBy("zone_id").parquet(str(silver / name))
    n = spark.read.parquet(str(silver / "fct_zone_crossing")).where(f"zone_id IN ({', '.join(map(repr, zones))})")
    shown = silver.relative_to(ROOT) if silver.is_relative_to(ROOT) else silver
    print(f"Wrote {n.count()} crossings for {','.join(zones)} {a.start}..{a.end} to {shown}")
    spark.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

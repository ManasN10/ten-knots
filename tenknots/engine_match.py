"""Engine match test: the same crossings.sql in Spark and in DuckDB must give the same rows and values.

    python -m tenknots.engine_match            # Chesapeake, Oct 1 to Nov 8, 2025 (the window DESIGN.md opened)

Runs both engines fresh on the same bronze files, times them, compares every output row and column, and
writes docs/engine_match.md and docs/engine_match.json. Values must agree to six decimals. Exit 1 on a mismatch.
"""

from __future__ import annotations

import argparse
import datetime as dt
import decimal
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from tenknots import crossings, duck_crossings

ROOT = Path(__file__).resolve().parents[1]
TOL = 5e-7  # agreement to six decimals
KEYS = {
    "fct_zone_crossing": ["zone_id", "mmsi", "crossing_no"],
    "speed_histogram": ["zone_id", "ship_group", "rule_on", "band", "speed_bin"],
    "speed_profile": ["zone_id", "ship_group", "rule_on", "distance_bin"],
}


def _normal(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in df.columns:
        if isinstance(df[c].dtype, pd.DatetimeTZDtype):
            df[c] = df[c].dt.tz_convert("UTC").dt.tz_localize(None)
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].astype("datetime64[us]")
        elif c == "local_date":
            df[c] = pd.to_datetime(df[c]).dt.date
        elif df[c].dtype == object and len(df[c].dropna()) and isinstance(df[c].dropna().iloc[0], decimal.Decimal):
            df[c] = df[c].astype(float)
    return df


def compare(name: str, spark_df: pd.DataFrame, duck_df: pd.DataFrame) -> dict:
    keys = KEYS[name]
    s, d = _normal(spark_df), _normal(duck_df)
    m = s.merge(d, on=keys, how="outer", suffixes=("_spark", "_duck"), indicator=True)
    only_spark, only_duck = int((m._merge == "left_only").sum()), int((m._merge == "right_only").sum())
    both = m[m._merge == "both"]
    worst, bad = 0.0, {}
    for c in [c for c in s.columns if c not in keys]:
        a, b = both[f"{c}_spark"], both[f"{c}_duck"]
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b) and not pd.api.types.is_bool_dtype(a):
            a, b = a.astype(float), b.astype(float)
            diff = (a - b).abs()
            same = (diff <= TOL) | (a.isna() & b.isna())
            worst = max(worst, float(np.nanmax(diff.where(~(a.isna() & b.isna())), initial=0.0)))
        else:
            same = (a == b) | (a.isna() & b.isna())
        if (~same).sum():
            bad[c] = int((~same).sum())
    return {"table": name, "spark_rows": len(s), "duck_rows": len(d), "only_spark": only_spark,
            "only_duck": only_duck, "columns": len(s.columns), "columns_differing": bad,
            "max_abs_diff": worst, "match": not (only_spark or only_duck or bad or len(s) != len(d))}  # fmt: skip


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=dt.date.fromisoformat, default=dt.date(2025, 10, 1))
    p.add_argument("--end", type=dt.date.fromisoformat, default=dt.date(2025, 11, 8))
    p.add_argument("--zones", default="CHES")
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--out", type=Path, default=ROOT / "docs")
    a = p.parse_args(argv)
    zones = a.zones.split(",")
    try:
        commit = crossings.design_commit()
    except crossings.SealError as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 3

    t0 = time.perf_counter()
    spark = crossings.spark_session("engine-match")
    outs = crossings.build(spark, a.data, a.start, a.end, zones, True)
    spark_dfs = {}
    for name, df in zip(KEYS, outs):
        spark_dfs[name] = df.toPandas() if name != "fct_zone_crossing" else None
    # timestamps: go through Parquet, as the pipeline does, rather than toPandas
    tmp = a.data / "scratch" / "engine_match_spark"
    outs[0].write.mode("overwrite").parquet(str(tmp))
    spark_dfs["fct_zone_crossing"] = pd.read_parquet(tmp)
    spark.stop()
    spark_s = time.perf_counter() - t0

    t0 = time.perf_counter()
    con = duck_crossings.connect()
    duck_dfs = dict(zip(KEYS, duck_crossings.build(con, a.data, a.start, a.end, zones, True)))
    con.close()
    duck_s = time.perf_counter() - t0

    results = [compare(n, spark_dfs[n], duck_dfs[n]) for n in KEYS]
    ok = all(r["match"] for r in results)
    days = len(crossings.bronze_paths(a.data, a.start, a.end))
    summary = {"zones": zones, "start": str(a.start), "end": str(a.end), "bronze_files": days,
               "design_commit": commit, "spark_seconds": round(spark_s, 1), "duckdb_seconds": round(duck_s, 1),
               "tolerance": TOL, "match": ok, "tables": results,
               "run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}  # fmt: skip
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "engine_match.json").write_text(json.dumps(summary, indent=2) + "\n")
    lines = [
        "# Engine match",
        "",
        "Written by `python -m tenknots.engine_match`.",
        "",
        f"The same `sql/crossings.sql` ran in Spark (local mode) and in DuckDB on the same {days} bronze files "
        f"({', '.join(zones)}, {a.start} to {a.end}, plus one day on each side). DuckDB needs three function names "
        "changed (`tenknots/duck_crossings.py` swaps them and checks each swap); the logic is the same text.",
        "",
        f"**Result: {'MATCH' if ok else 'MISMATCH'}.** Same rows, and every value equal to six decimals "
        f"(tolerance {TOL}).",
        "",
        "| Table | Spark rows | DuckDB rows | Only in Spark | Only in DuckDB | Columns | Columns differing "
        "| Largest difference |",
        "|---|---|---|---|---|---|---|---|",
        *[
            f"| {r['table']} | {r['spark_rows']:,} | {r['duck_rows']:,} | {r['only_spark']} | {r['only_duck']} | "
            f"{r['columns']} | {', '.join(f'{k} ({v})' for k, v in r['columns_differing'].items()) or 'none'} | "
            f"{r['max_abs_diff']:.1e} |"
            for r in results
        ],  # fmt: skip
        "",
        "| Engine | Run time (s) | DPU-hours | Cost |",
        "|---|---|---|---|",
        f"| Spark, laptop | {spark_s:.1f} | none (laptop) | $0 |",
        f"| DuckDB, laptop | {duck_s:.1f} | none (laptop) | $0 |",
        "",
        "Run time includes starting the engine and reading the files, and Spark's includes writing its crossing "
        "table to Parquet once to read the timestamps back exactly.",
        "",
    ]
    (a.out / "engine_match.md").write_text("\n".join(lines))
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

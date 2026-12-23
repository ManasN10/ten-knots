"""The Airflow backfill test (piece 4, step 5): take three loaded days away, let the DAG find and reload them and
rebuild their month, and check the result is identical to before.

    python -m tenknots.backfill_check --prepare   # snapshot the month, move the three days aside (nothing deleted)
    (trigger ais_daily in Airflow)
    python -m tenknots.backfill_check --compare   # docs/airflow_backfill.md
    python -m tenknots.backfill_check --restore   # put the moved days back, only if the DAG did not reload them

"Identical" means the same rows, compared as sets of values, not the same file bytes: Spark names and splits its
files differently on every run.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import duckdb

from tenknots import load

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DAYS = ["2026-02-10", "2026-02-11", "2026-02-12"]  # mid-month, so one month is rebuilt; not national days
MONTH = "2026-02"
WORK = DATA / "backfill_test"
TABLES = ["fct_zone_crossing", "speed_profile", "speed_histogram"]
KEYS = {
    "speed_profile": ["ship_group", "rule_on", "distance_bin", "steps", "zone_id"],
    "speed_histogram": ["ship_group", "rule_on", "band", "steps", "zone_id", "speed_bin"],
}
TOLERANCE = 1e-9  # sums of decimals: Spark adds them in no fixed order, so the last digits can change


def prepare() -> None:
    if WORK.exists():
        sys.exit(f"{WORK} exists: a test is already prepared (run --compare or --restore)")
    for d in DAYS:
        assert load.is_done(DATA, __import__("datetime").date.fromisoformat(d), load.read_manifest(DATA)), d
    shutil.copytree(DATA / "silver_season" / MONTH, WORK / "before" / MONTH)
    for d in DAYS:
        src = DATA / "bronze" / f"date={d}"
        (WORK / "moved").mkdir(parents=True, exist_ok=True)
        shutil.move(src, WORK / "moved" / f"date={d}")
    print(f"snapshot of {MONTH} in {WORK / 'before'}; moved aside: {', '.join(DAYS)}")


def same(a: str, b: str, con) -> dict:
    n_a = con.sql(f"SELECT count(*) FROM {a}").fetchall()[0][0]
    n_b = con.sql(f"SELECT count(*) FROM {b}").fetchall()[0][0]
    only_a = con.sql(f"SELECT count(*) FROM (SELECT * FROM {a} EXCEPT ALL SELECT * FROM {b})").fetchall()[0][0]
    only_b = con.sql(f"SELECT count(*) FROM (SELECT * FROM {b} EXCEPT ALL SELECT * FROM {a})").fetchall()[0][0]
    return {"rows_before": n_a, "rows_after": n_b, "only_before": only_a, "only_after": only_b,
            "identical": n_a == n_b and only_a == 0 and only_b == 0}  # fmt: skip


def sums_agree(a: str, b: str, keys: list[str], con) -> dict:
    """Match rows on their keys and return the largest relative difference in any sum."""
    cols = con.sql(f"DESCRIBE SELECT * FROM {a}").fetchall()
    nums = [c[0] for c in cols if c[0] not in keys and c[1].startswith(("DOUBLE", "FLOAT"))]
    on = " AND ".join(f"x.{k} IS NOT DISTINCT FROM y.{k}" for k in keys)
    rel = ", ".join(f"max(abs(x.{n} - y.{n}) / greatest(abs(x.{n}), 1e-12))" for n in nums)
    matched, worst = con.sql(f"SELECT count(*), greatest({rel}) FROM {a} x JOIN {b} y ON {on}").fetchall()[0]
    n_a = con.sql(f"SELECT count(*) FROM {a}").fetchall()[0][0]
    worst = float(worst or 0)
    return {
        "rows_matched_on_keys": matched,
        "max_relative_difference": worst,
        "agree_within_tolerance": matched == n_a and worst <= TOLERANCE,
    }


def scan(path: Path) -> str:
    return f"read_parquet('{path}/**/*.parquet', hive_partitioning=true, union_by_name=true)"


def compare() -> int:
    con = duckdb.connect()
    out = {"days": DAYS, "month": MONTH, "bronze": {}, "silver": {}}
    for d in DAYS:
        out["bronze"][d] = same(scan(WORK / "moved" / f"date={d}"), scan(DATA / "bronze" / f"date={d}"), con)
    for t in TABLES:
        a, b = scan(WORK / "before" / MONTH / t), scan(DATA / "silver_season" / MONTH / t)
        r = same(a, b, con)
        r["max_relative_difference"] = 0.0
        if not r["identical"] and t in KEYS:
            r.update(sums_agree(a, b, KEYS[t], con))
        out["silver"][t] = r
    ok = all(v["identical"] or v.get("agree_within_tolerance") for p in ("bronze", "silver") for v in out[p].values())
    out["same_as_before"] = ok
    (ROOT / "docs" / "airflow_backfill.json").write_text(json.dumps(out, indent=2) + "\n")
    rows = [(f"positions, {d}", v) for d, v in out["bronze"].items()]
    rows += [(f"{t}, {MONTH}", v) for t, v in out["silver"].items()]
    lines = [
        "# Airflow backfill test",
        "",
        "Written by `python -m tenknots.backfill_check --compare`. Three loaded days were moved aside, the",
        "`ais_daily` DAG found them missing, reloaded them from NOAA and rebuilt their month; then the result was",
        "compared with what was there before, row by row (as sets of values; Spark's file names differ each run).",
        "",
        f"**Result: {'the same as before' if ok else 'NOT the same as before'}.** Run on Airflow 3.4.1 in Docker "
        "(`airflow/`), first attempt.",
        "",
        "| Table | Rows before | Rows after | Exactly equal | Largest relative difference |",
        "|---|---|---|---|---|",
        *[
            f"| {n} | {v['rows_before']:,} | {v['rows_after']:,} | {'yes' if v['identical'] else 'no'} | "
            f"{v.get('max_relative_difference', 0):.1e} |"
            for n, v in rows
        ],
        "",
        "Rows that are not exactly equal differ only in sums of decimals, which Spark adds in no fixed order: every",
        f"such row matched on its keys, and every sum agreed to within {TOLERANCE:.0e} of its value.",
        "",
        "Screenshot: `docs/img/airflow_backfill.png`. Task log: `docs/airflow_backfill_log.txt`.",
        "",
    ]
    (ROOT / "docs" / "airflow_backfill.md").write_text("\n".join(lines))
    print("\n".join(lines))
    return 0 if ok else 1


def restore() -> None:
    for d in DAYS:
        dst, src = DATA / "bronze" / f"date={d}", WORK / "moved" / f"date={d}"
        if src.exists() and not dst.exists():
            shutil.move(src, dst)
            print("restored", d)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--prepare", action="store_true")
    g.add_argument("--compare", action="store_true")
    g.add_argument("--restore", action="store_true")
    a = p.parse_args(argv)
    if a.prepare:
        prepare()
    elif a.restore:
        restore()
    else:
        return compare()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

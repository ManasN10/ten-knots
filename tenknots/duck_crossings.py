"""The crossing job in DuckDB, from the same sql/crossings.sql, for the engine match test.

The SQL is written for Spark. A few Spark functions have different names in DuckDB; `duck_sql` swaps
them and checks that every swap matched, so the two engines always run the same logic. The post-steps
(ship group, date window, seal, histogram and profile) are the same text as in tenknots.crossings.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import duckdb
import pandas as pd

from tenknots import crossings

# (pattern, replacement, expected matches). Each must match exactly that many times.
SWAPS = [
    (r"TIMESTAMP_SECONDS\(\(UNIX_TIMESTAMP\(started_at\) \+ UNIX_TIMESTAMP\(ended_at\)\) DIV 2\)",
     "make_timestamp(CAST(floor((epoch(started_at) + epoch(ended_at)) / 2) AS BIGINT) * 1000000)", 1),
    (r"UNIX_TIMESTAMP\(", "epoch(", 6),
    (r"TO_DATE\(FROM_UTC_TIMESTAMP\(mid_at, 'America/New_York'\)\)",
     "CAST(timezone('America/New_York', CAST(mid_at AS TIMESTAMPTZ)) AS DATE)", 1),
]  # fmt: skip


def duck_sql(variant: str = "main") -> str:
    text = crossings.sql_text(variant)
    for pattern, new, n in SWAPS:
        text, count = re.subn(pattern, new, text)
        if count != n:
            raise ValueError(f"expected {n} matches for {pattern!r}, found {count}")
    return text


def connect(threads: int | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.sql("SET TimeZone = 'UTC'")
    if threads:
        con.sql(f"SET threads = {threads}")
    return con


def build(con, data: Path, start: dt.date, end: dt.date, zones: list[str], include_rule_on: bool, variant="main"):
    """Return fct, histogram and profile as pandas DataFrames."""
    paths = crossings.bronze_paths(data, start, end)
    if not paths:
        raise SystemExit(f"no bronze files for {start}..{end}")
    names = ", ".join(f"'{p}'" for p in paths)
    cols = ", ".join(crossings.PING_COLS)
    con.sql(f"CREATE OR REPLACE TEMP VIEW pings AS SELECT {cols} FROM read_parquet([{names}])")
    z = pd.read_csv(crossings.ZONES, dtype={"on_utc": str, "off_utc": str}).drop(columns="line_status")
    z = z[z.zone_id.isin(zones)]
    con.register("zones_raw", z)
    con.sql("""CREATE OR REPLACE TEMP TABLE dim_zone AS
               SELECT * REPLACE (strptime(on_utc, '%Y-%m-%d %H:%M:%S') AS on_utc,
                                 strptime(off_utc, '%Y-%m-%d %H:%M:%S') AS off_utc) FROM zones_raw""")
    for q in duck_sql(variant).split(";"):
        if re.sub(r"--.*", "", q).strip():
            con.sql(q)
    con.sql("CREATE OR REPLACE TEMP TABLE int_crossings_t AS SELECT * FROM int_crossings")
    seal = "" if include_rule_on else "AND NOT rule_on"
    con.sql(f"""CREATE OR REPLACE TEMP TABLE kept_crossings AS
        SELECT *, {crossings.SHIP_GROUP} AS ship_group, {crossings.edge_sql(paths)}
        FROM fct_zone_crossing
        WHERE local_date BETWEEN DATE'{start}' AND DATE'{end}' {seal}""")
    con.sql("""CREATE OR REPLACE TEMP VIEW kept_steps AS
        SELECT c.zone_id, k.ship_group, k.rule_on, c.band, c.nm, c.sog, c.step_nm, c.step_min
        FROM int_crossings_t c
        JOIN kept_crossings k USING (zone_id, mmsi, crossing_no)
        WHERE c.is_new = 0 AND NOT c.is_stopped""")
    fct = con.sql("SELECT * FROM kept_crossings").df()
    histogram = con.sql("""
        SELECT zone_id, ship_group, rule_on, band, FLOOR(sog * 4) / 4 AS speed_bin,
               SUM(step_nm) AS miles, COUNT(*) AS steps
        FROM kept_steps WHERE band IS NOT NULL GROUP BY ALL""").df()
    profile = con.sql("""
        SELECT zone_id, ship_group, rule_on, CAST(CEIL(nm) AS INT) AS distance_bin,
               SUM(step_nm) AS miles, CAST(SUM(step_min) AS DOUBLE) AS minutes, COUNT(*) AS steps
        FROM kept_steps WHERE nm > 0 AND nm <= 35 GROUP BY ALL""").df()
    return fct, histogram, profile

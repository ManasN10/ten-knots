"""The DuckDB copy of the crossing job must agree with Spark. Run: pytest -q tests/test_duck_crossings.py"""

import datetime as dt

import pandas as pd
from test_crossings import track
from test_crossings_job import spark, write_bronze  # noqa: F401  (fixture)

from tenknots import crossings, duck_crossings, engine_match


def test_every_swap_matches_once_and_spark_names_are_gone():
    text = duck_crossings.duck_sql()
    for name in ["UNIX_TIMESTAMP", "TIMESTAMP_SECONDS", "FROM_UTC_TIMESTAMP", " DIV "]:
        assert name not in text
    assert len(text.splitlines()) == len(crossings.sql_text().splitlines())


def test_engines_agree_on_mixed_tracks(spark, tmp_path):  # noqa: F811
    rows = (
        track(t0="2025-10-20 12:00")
        + [(2, *r[1:]) for r in track(speed=lambda r: 8 if r < 18 else 14, t0="2025-10-21 01:00", outbound=True)]
        + [(3, *r[1:]) for r in track(t0="2025-11-03 09:00", stop=(12, 30))]
        + [(4, *r[1:6], 80) for r in track(t0="2025-11-02 23:40", gap=(25, 21))]
    )
    write_bronze(tmp_path, rows)
    args = (tmp_path, dt.date(2025, 10, 20), dt.date(2025, 11, 3), ["CHES"], True)
    s = crossings.build(spark, *args)
    tmp = tmp_path / "fct"
    s[0].write.parquet(str(tmp))
    spark_dfs = [pd.read_parquet(tmp), s[1].toPandas(), s[2].toPandas()]
    d = duck_crossings.build(duck_crossings.connect(), *args)
    assert len(spark_dfs[0]) == 4
    for name, a, b in zip(engine_match.KEYS, spark_dfs, d):
        r = engine_match.compare(name, a, b)
        assert r["match"], r

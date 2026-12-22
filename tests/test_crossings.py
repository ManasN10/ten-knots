"""Made-up tracks with known answers. Run: pytest -q tests/test_crossings.py

Timestamps go into Spark as text and are cast there. Handing Spark naive pandas timestamps
lets the laptop's own time zone shift every time by 4 or 5 hours without any error.
"""

import pathlib
import re

import numpy as np
import pandas as pd
import pytest
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = pathlib.Path(__file__).resolve().parents[1]
SQL = (ROOT / "sql" / "crossings.sql").read_text()
ZONES = ROOT / "data_ref" / "zones.csv"
LAT0, LON0 = 37.01025, -75.96403
COLS = ["mmsi", "base_date_time", "longitude", "latitude", "sog", "length", "vessel_type"]


@pytest.fixture(scope="session")
def spark():
    s = (
        SparkSession.builder.master("local[2]")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    z = pd.read_csv(ZONES, dtype={"on_utc": str, "off_utc": str}).drop(columns="line_status")
    to_spark(s, z, ["on_utc", "off_utc"]).createOrReplaceTempView("dim_zone")
    yield s
    s.stop()


def to_spark(spark, df, time_cols):
    out = spark.createDataFrame(df)
    for c in time_cols:
        out = out.withColumn(c, F.to_timestamp(c, "yyyy-MM-dd HH:mm:ss"))
    return out


def pos(r, bearing=100):
    b = np.deg2rad(bearing)
    return (LON0 + r * np.sin(b) / 60 / np.cos(np.deg2rad(LAT0)), LAT0 + r * np.cos(b) / 60)


def track(speed=lambda r: 12, start=38, end=1, t0="2025-10-20 12:00", stop=None, gap=None, outbound=False):
    """One ping a minute along a bearing of 100 degrees. stop=(miles, minutes); gap=(from, to) in miles."""
    r, t, rows, stopped = (end if outbound else start), pd.Timestamp(t0), [], False
    while (r < start) if outbound else (r > end):
        if stop and not stopped and r < stop[0]:
            rows += [(1, t + pd.Timedelta(minutes=k), *pos(r), 0.1, 200, 70) for k in range(stop[1])]
            t += pd.Timedelta(minutes=stop[1])
            stopped = True
        v = speed(r)
        if not (gap and gap[0] > r > gap[1]):
            rows.append((1, t, *pos(r), float(v), 200, 70))
        r += (1 if outbound else -1) * v / 60
        t += pd.Timedelta(minutes=1)
    return rows


def crossings(spark, rows):
    d = pd.DataFrame(rows, columns=COLS)
    d["base_date_time"] = pd.to_datetime(d.base_date_time).dt.strftime("%Y-%m-%d %H:%M:%S")
    to_spark(spark, d, ["base_date_time"]).createOrReplaceTempView("pings")
    for q in SQL.split(";"):
        if re.sub(r"--.*", "", q).strip():
            spark.sql(q)
    return spark.sql(
        "SELECT *, UNIX_TIMESTAMP(started_at) AS started_epoch FROM fct_zone_crossing ORDER BY started_at"
    ).collect()


def near(x, y, tol=0.02):
    return abs(float(x) - y) <= tol * y


def one(rows):
    assert len(rows) == 1
    return rows[0]


def test_00_clock_is_utc_on_any_machine(spark):
    # 38 miles out at 12:00 UTC, at 12 knots, crosses the 35-mile line at 12:16 UTC
    c = one(crossings(spark, track()))
    assert c.started_epoch == int(pd.Timestamp("2025-10-20 12:16", tz="UTC").timestamp())


def test_01_steady(spark):
    c = one(crossings(spark, track()))
    assert c.is_inbound and not c.rule_on and not c.near_switch
    assert near(c.in_elapsed_minutes_per_20nm, 100) and near(c.out_elapsed_minutes_per_20nm, 100)
    assert c.in_share_nm_over_10 == 1


def test_02_slows_inside(spark):
    c = one(crossings(spark, track(lambda r: 14 if r > 20 else 9)))
    assert near(c.in_elapsed_minutes_per_20nm, 133.3) and near(c.out_elapsed_minutes_per_20nm, 85.7)
    assert c.in_share_nm_over_10 == 0


def test_03_two_positions_same_minute(spark):
    a = track()
    x = a[50]
    c = one(crossings(spark, a + [(1, x[1], x[2] + 0.002, x[3], 12.0, 200, 70)]))
    assert near(c.in_elapsed_minutes_per_20nm, 100)


def test_04_anchored_between_bands(spark):
    c = one(crossings(spark, track(stop=(21, 180))))
    assert near(c.in_elapsed_minutes_per_20nm, 100) and near(c.stopped_minutes, 180)


def test_05_anchored_inside(spark):
    c = one(crossings(spark, track(stop=(10, 180))))
    assert near(c.in_elapsed_minutes_per_20nm, 101.5) and near(c.stopped_minutes, 180)


def test_06_gps_spike(spark):
    a = track()
    x = a[60]
    a[60] = (x[0], x[1], x[2], x[3] + 1.2, x[4], 200, 70)
    assert near(one(crossings(spark, a)).out_elapsed_minutes_per_20nm, 100)


def test_07_short_reception_gap(spark):
    assert near(one(crossings(spark, track(gap=(32, 22.1)))).in_elapsed_minutes_per_20nm, 100)


def test_08_long_reception_gap(spark):
    assert crossings(spark, track(gap=(33, 17))) == []


def test_09_in_port_out(spark):
    port = [
        (1, pd.Timestamp("2025-10-20 15:10") + pd.Timedelta(minutes=k), -76.3, 36.95, 0.0, 200, 70) for k in range(1200)
    ]
    c = crossings(spark, track() + port + track(t0="2025-10-21 13:00", outbound=True))
    assert [x.is_inbound for x in c] == [True, False]


def test_10_touches_switch(spark):
    assert one(crossings(spark, track(t0="2025-11-01 02:00"))).near_switch


def test_11_local_date_after_clock_change(spark):
    c = one(crossings(spark, track(t0="2025-11-03 03:00")))
    assert str(c.local_date) == "2025-11-02" and c.rule_on


def test_12_two_kinds_of_average(spark):
    c = one(crossings(spark, track(lambda r: 12 if r > 18 else (6 if r > 11.5 else 14))))
    assert near(c.in_avg_speed_time, 8.4) and near(c.in_avg_speed_dist, 10.0)


def test_13_bay_side_is_not_ocean(spark):
    rows = [
        (
            1,
            pd.Timestamp("2025-10-20 12:00") + pd.Timedelta(minutes=k),
            -75.95,
            37.115 + k * 0.0002,
            5.0,
            200,
            70,
        )
        for k in range(200)
    ]
    assert crossings(spark, rows) == []


@pytest.mark.parametrize(
    "zone,ocean,harbor",
    [
        ("CHES", (36.95, -75.60), (36.95, -76.20)),
        ("NYNJ", (40.30, -73.60), (40.60, -74.05)),
        ("DELB", (38.70, -74.70), (39.10, -75.25)),
        ("MORE", (34.40, -76.65), (34.73, -76.68)),
    ],
)
def test_14_ocean_side_every_port(zone, ocean, harbor):
    z = pd.read_csv(ZONES).set_index("zone_id").loc[zone]

    def side(p):
        return (z.lat_b - z.lat_a) * (p[1] - z.lon_a) - (z.lon_b - z.lon_a) * (p[0] - z.lat_a) > 0

    assert side(ocean) and not side(harbor)

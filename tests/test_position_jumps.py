"""Bad positions that the crossing SQL's spike filter keeps, and the dbt flag that catches them.

Step 3 of sql/crossings.sql drops a position only when both legs, in and out, are faster than 50 knots. Three
season crossings got through (docs/incidents.md):
- a single position 25 miles off, followed by a 54-minute reception gap, so the leg back looked like 28 knots;
- one ID reporting from two places in runs of several positions (a ship sharing its ID with another
  transmitter), so no position is a lone spike.
The SQL stays as it is (changing it would change the published first window). dbt's fct_zone_crossing flags
any crossing over 60 knots on average in either band as is_position_jump, and the range tests skip it. These
tests run each pattern through the real SQL and check that the flag's rule catches the result.
"""

import pandas as pd
import pytest
from pyspark.sql import SparkSession
from test_crossings import ZONES, crossings, one, pos, to_spark, track

JUMP_KNOTS = 60  # dbt var position_jump_knots


@pytest.fixture(scope="module")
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


def knots(minutes_per_20nm: float) -> float:
    return 1200 / minutes_per_20nm


def flagged(c) -> bool:
    return knots(c.in_elapsed_minutes_per_20nm) > JUMP_KNOTS or knots(c.out_elapsed_minutes_per_20nm) > JUMP_KNOTS


def ping(t, r, sog):
    return (1, t, *pos(r), float(sog), 200, 70)


def test_spike_next_to_a_long_gap_survives_the_filter_and_is_flagged(spark):
    t = pd.Timestamp("2025-10-20 12:00")
    rows = [ping(t + pd.Timedelta(minutes=k), 34, 0.1) for k in range(30)]  # at anchor, 34 miles out
    t += pd.Timedelta(minutes=30)
    rows.append(ping(t, 23, 12))  # one bad position 11 miles away: 660 knots in
    t += pd.Timedelta(minutes=50)  # no reception for 50 minutes, so the leg out looks like 7 knots
    r = 17.0
    while r > 1:  # the ship sails in at 12 knots
        rows.append(ping(t, r, 12))
        r -= 0.2
        t += pd.Timedelta(minutes=1)
    c = one(crossings(spark, rows))
    assert knots(c.out_elapsed_minutes_per_20nm) > 600  # the spike is the outside band's only moving step
    assert flagged(c)


def test_one_id_in_two_places_survives_the_filter_and_is_flagged(spark):
    ship = track()  # a ship sailing in at 12 knots, one position a minute
    rows = []
    for k, x in enumerate(ship):
        if k % 10 in (1, 2):  # every 10 minutes, a second transmitter with the same ID reports for two minutes
            rows.append(ping(x[1], 30, 0.0))  # from a fixed spot 30 miles out, so neither is a lone spike
        else:
            rows.append(x)
    c = one(crossings(spark, rows))
    assert flagged(c)


def test_a_clean_track_is_not_flagged(spark):
    assert not flagged(one(crossings(spark, track())))

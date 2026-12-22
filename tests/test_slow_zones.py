"""Slow-zone day exclusions. Run: pytest -q tests/test_slow_zones.py"""

import datetime as dt

from tenknots.slow_zones import excluded_days

WINDOW = (dt.date(2025, 10, 1), dt.date(2025, 11, 8))


def test_window_is_clean_counting_from_announcement():
    assert excluded_days("CHES", *WINDOW).empty


def test_strict_check_drops_november_7_and_8():
    d = excluded_days("CHES", *WINDOW, count_from="effective")
    assert [str(x) for x in d.local_date] == ["2025-11-07", "2025-11-08"]
    assert set(d.slow_zone) == {"East of Virginia Beach, VA"}  # name as NOAA spells it


def test_ocean_city_box_is_too_far_north_for_the_chesapeake():
    d = excluded_days("CHES", dt.date(2025, 10, 26), dt.date(2025, 11, 6), count_from="effective")
    assert d.empty


def test_delaware_bay_sees_ocean_city():
    d = excluded_days("DELB", dt.date(2025, 10, 26), dt.date(2025, 10, 31), count_from="effective")
    assert len(d) == 6


def test_switch_off_window_is_clean_at_the_chesapeake():
    # April 1 to May 31, 2026: no announced zone reaches the Chesapeake outside band (docs/slow_zones.md)
    for how in ["announced", "effective"]:
        assert excluded_days("CHES", dt.date(2026, 4, 1), dt.date(2026, 5, 31), count_from=how).empty


def test_every_row_has_a_source():
    import pandas as pd

    from tenknots.slow_zones import SLOW

    s = pd.read_csv(SLOW)
    assert s.source_url.str.startswith("https://").all()
    assert (s.north > s.south).all() and (s.east > s.west).all()

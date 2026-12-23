import gzip

import pandas as pd
import pytest

from tenknots import crossings, season_result, waves


def test_decision_rule_branches():
    assert season_result.branch(12.0) == "continue"
    assert season_result.branch(12.1) == "continue, and add April and May 2024"
    assert season_result.branch(20.0) == "continue, and add April and May 2024"
    assert season_result.branch(20.1) == "description only"


def test_keep_leaves_out_crawls_edges_and_slow_ships_outside():
    m = "elapsed_minutes_per_20nm"
    x = pd.DataFrame({
        f"in_{m}": [100, 601, 100, 100, 100],
        f"out_{m}": [100, 100, 100, 1200 / 4.9, 1200 / 5.1],
        "at_data_edge": [False, False, True, False, False],
    })  # fmt: skip
    assert season_result.keep(x).index.tolist() == [0, 4]
    assert season_result.keep(x, slow_rule=False).index.tolist() == [0, 3, 4]


def test_rule_on_rows_need_the_amendment(monkeypatch):
    def refuse(repo=None):
        raise crossings.SealError("DESIGN.md has no season amendment.")

    monkeypatch.setattr(crossings, "amendment_commit", refuse)
    with pytest.raises(crossings.SealError):
        season_result.load(("off_switch",), rule_off_only=False)


def test_daily_waves_join_files_split_at_a_utc_month_boundary(tmp_path):
    # 03:00 UTC May 1 is 23:00 EDT April 30, so April 30 has readings in both monthly files.
    head = "#YY  MM DD hh mm WDIR WSPD GST  WVHT\n"
    a, b = tmp_path / "a.txt.gz", tmp_path / "b.txt.gz"
    a.write_bytes(gzip.compress((head + "2026 04 30 20 00 0 0 0 1.00\n").encode()))
    b.write_bytes(gzip.compress((head + "2026 05 01 03 00 0 0 0 2.00\n").encode()))
    d = waves.daily(a, b)
    assert d.local_date.astype(str).tolist() == ["2026-04-30"]
    assert d.wave_height_m.iloc[0] == 1.5 and d.readings.iloc[0] == 2


def test_a_window_counts_as_built_from_its_parquet_files(tmp_path, monkeypatch):
    # Spark here writes no _SUCCESS marker, so availability must come from the files themselves.
    monkeypatch.setattr(season_result, "WINDOWS_DIR", tmp_path)
    assert not season_result.available("main")
    part = tmp_path / "off_switch" / "fct_zone_crossing" / "zone_id=CHES"
    part.mkdir(parents=True)
    (part / "part-0.parquet").write_bytes(b"")
    assert season_result.available("main") and not season_result.available("pooled")


def test_month_boundary_keeps_the_whole_crossing_once():
    from tenknots import season

    t = "2025-10-30 22:55:00+00"
    x = pd.DataFrame({
        "zone_id": ["CHES", "CHES", "MORE", "MORE", "CHES"],
        "mmsi": [1, 1, 2, 2, 3],
        "started_at": [t, t, t, t, t],
        "ended_at": ["2025-11-01 20:00:00+00", "2025-11-11 02:00:00+00", "2025-11-01 20:00:00+00",
                     "2025-11-30 20:00:00+00", "2025-10-31 02:00:00+00"],
        "at_data_edge": [True, False, True, True, False],
    })  # fmt: skip
    k = season.drop_cut_copies(x).sort_values(["zone_id", "mmsi"])
    assert k.index.tolist() == [1, 4, 3]

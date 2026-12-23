"""The crossing job and its seal. Run: pytest -q tests/test_crossings_job.py"""

import datetime as dt
import subprocess

import pandas as pd
import pytest
from test_crossings import COLS, track

from tenknots import crossings


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@example.com", *args],
                   check=True, capture_output=True)  # fmt: skip


@pytest.fixture
def repo(tmp_path):
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    git(work, "remote", "add", "origin", str(remote))
    (work / "README.md").write_text("x\n")
    git(work, "add", "README.md")
    git(work, "commit", "-q", "-m", "start")
    return work


def test_seal_refuses_without_design(repo):
    with pytest.raises(crossings.SealError, match="does not exist"):
        crossings.design_commit(repo)


def test_seal_refuses_uncommitted_design(repo):
    (repo / "DESIGN.md").write_text("plan\n")
    with pytest.raises(crossings.SealError, match="not committed"):
        crossings.design_commit(repo)


def test_seal_refuses_changed_or_unpushed_design(repo):
    (repo / "DESIGN.md").write_text("plan\n")
    git(repo, "add", "DESIGN.md")
    git(repo, "commit", "-q", "-m", "design")
    with pytest.raises(crossings.SealError, match="not pushed"):
        crossings.design_commit(repo)
    git(repo, "push", "-q", "origin", "main")
    (repo / "DESIGN.md").write_text("plan, edited after the fact\n")
    with pytest.raises(crossings.SealError, match="uncommitted changes"):
        crossings.design_commit(repo)


def test_seal_opens_when_design_is_committed_and_pushed(repo):
    (repo / "DESIGN.md").write_text("plan\n")
    git(repo, "add", "DESIGN.md")
    git(repo, "commit", "-q", "-m", "design")
    git(repo, "push", "-q", "origin", "main")
    assert len(crossings.design_commit(repo)) == 40


def test_cli_refuses_include_rule_on(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(crossings, "ROOT", tmp_path)
    assert crossings.main(["--start", "2025-10-01", "--end", "2025-10-02", "--include-rule-on"]) == 3
    assert "Refused" in capsys.readouterr().err


@pytest.fixture(scope="module")
def spark():
    s = crossings.spark_session("test")
    s.conf.set("spark.sql.shuffle.partitions", "4")
    yield s


def write_bronze(data, rows):
    d = pd.DataFrame(rows, columns=COLS)
    d["base_date_time"] = pd.to_datetime(d.base_date_time).dt.tz_localize("UTC")
    for day, part in d.groupby(d.base_date_time.dt.date):
        out = data / "bronze" / f"date={day}" / "part-0.parquet"
        out.parent.mkdir(parents=True, exist_ok=True)
        part.to_parquet(out, index=False, coerce_timestamps="us")  # as DuckDB writes them


def test_job_writes_rule_off_rows_only_by_default(spark, tmp_path):
    write_bronze(tmp_path, track(t0="2025-10-20 12:00") + track(t0="2025-11-03 12:00"))
    args = (spark, tmp_path, dt.date(2025, 10, 20), dt.date(2025, 11, 3), ["CHES"])
    fct, hist, prof = crossings.build(*args, include_rule_on=False)
    assert [r.rule_on for r in fct.collect()] == [False]
    assert {r.rule_on for r in hist.collect()} == {False}
    assert {r.rule_on for r in prof.collect()} == {False}
    fct, hist, prof = crossings.build(*args, include_rule_on=True)
    assert sorted(r.rule_on for r in fct.collect()) == [False, True]


def test_job_tables_match_the_crossing(spark, tmp_path):
    write_bronze(tmp_path, track(t0="2025-10-20 12:00"))
    fct, hist, prof = crossings.build(spark, tmp_path, dt.date(2025, 10, 20), dt.date(2025, 10, 20), ["CHES"], False)
    c = fct.collect()[0]
    assert c.ship_group == "cargo" and str(c.local_date) == "2025-10-20"
    h = hist.toPandas()
    assert set(h.band) == {"inside", "outside"} and set(h.speed_bin) == {12.0}
    p = prof.toPandas().set_index("distance_bin").sort_index()
    assert p.index.min() >= 1 and p.index.max() <= 35
    inside = p.loc[6:18]  # bins (5,6] .. (17,18] are the inside band
    assert abs(20 * inside.minutes.sum() / inside.miles.sum() - c.in_elapsed_minutes_per_20nm) < 2


def test_midnight_crossing_kept_by_local_date(spark, tmp_path):
    # Every ping is in the Oct 21 UTC file, but the midpoint (about 02:30 UTC) is 22:30 Eastern on Oct 20.
    # The job must read the day after the range to find it.
    write_bronze(tmp_path, track(t0="2025-10-21 01:00"))
    fct, _, _ = crossings.build(spark, tmp_path, dt.date(2025, 10, 20), dt.date(2025, 10, 20), ["CHES"], False)
    assert [str(r.local_date) for r in fct.collect()] == ["2025-10-20"]


def test_written_times_are_marked_utc(spark, tmp_path):
    import pyarrow.parquet as pq

    write_bronze(tmp_path, track(t0="2025-10-20 12:00"))
    fct, _, _ = crossings.build(spark, tmp_path, dt.date(2025, 10, 20), dt.date(2025, 10, 20), ["CHES"], False)
    fct.write.parquet(str(tmp_path / "out"))
    schema = pq.read_schema(next((tmp_path / "out").glob("*.parquet")))
    assert str(schema.field("started_at").type) == "timestamp[us, tz=UTC]"


def test_wide_gap_variant_swaps_band_edges_only():
    main, wide = crossings.sql_text("main"), crossings.sql_text("wide_gap")
    assert "nm < 15 THEN 'inside'" in wide and "nm >= 25 AND nm <= 35" in wide and "in_nm >= 6" in wide
    assert len(main.splitlines()) == len(wide.splitlines())
    assert sum(a != b for a, b in zip(main.splitlines(), wide.splitlines())) == 3


def test_one_position_per_ship_per_minute(spark, tmp_path):
    # Three reports in one minute, as AIS often sends: the staging step must keep exactly one
    rows = track(t0="2025-10-20 12:00")
    x = rows[40]
    extra = [(x[0], x[1] + pd.Timedelta(seconds=s), x[2] + 0.0001 * k, x[3], x[4], x[5], x[6])
             for k, s in enumerate([10, 40], start=1)]  # fmt: skip
    write_bronze(tmp_path, rows + extra)
    crossings.build(spark, tmp_path, dt.date(2025, 10, 20), dt.date(2025, 10, 20), ["CHES"], False)
    dup = spark.sql("SELECT mmsi, ts FROM stg_pings GROUP BY mmsi, ts HAVING COUNT(*) > 1").count()
    assert dup == 0


def test_crossing_cut_by_the_end_of_the_data_is_flagged(spark, tmp_path):
    # Two ships on Oct 20. The second is still in the corridor at midnight UTC, and there is no Oct 21 file,
    # so the job can't see how its crossing ends: it must say so rather than pass it off as complete.
    cut = [r for r in track(t0="2025-10-20 21:30") if r[1] < pd.Timestamp("2025-10-21")]
    write_bronze(tmp_path, track(t0="2025-10-20 12:00") + [(2, *r[1:]) for r in cut])
    fct, _, _ = crossings.build(spark, tmp_path, dt.date(2025, 10, 20), dt.date(2025, 10, 20), ["CHES"], False)
    assert {r.mmsi: r.at_data_edge for r in fct.collect()} == {1: False, 2: True}


def test_season_seal_needs_the_amendment_pushed(repo):
    (repo / "DESIGN.md").write_text("plan\n")
    git(repo, "add", "DESIGN.md")
    git(repo, "commit", "-q", "-m", "design")
    git(repo, "push", "-q", "origin", "main")
    with pytest.raises(crossings.SealError, match="no season amendment"):
        crossings.amendment_commit(repo)
    (repo / "DESIGN.md").write_text("plan\n\n**Amendment, 2026-12-23.** More.\n")
    git(repo, "commit", "-q", "-am", "amend")
    with pytest.raises(crossings.SealError, match="not pushed"):
        crossings.amendment_commit(repo)
    git(repo, "push", "-q", "origin", "main")
    assert crossings.amendment_commit(repo) == crossings.design_commit(repo)


def test_padding_loads_extra_days_but_keeps_only_the_window(spark, tmp_path):
    # The window is Oct 20 only. Oct 19 is loaded as padding: its crossing (ship 1) must not be kept, and ship 2's
    # crossing on Oct 20 is far from where the loaded data starts or stops.
    write_bronze(tmp_path, track(t0="2025-10-19 12:00") + [(2, *r[1:]) for r in track(t0="2025-10-20 12:00")])
    paths = crossings.bronze_paths(tmp_path, dt.date(2025, 10, 20), dt.date(2025, 10, 20), pad_days=7)
    assert any("2025-10-19" in p for p in paths)
    fct, _, _ = crossings.build(
        spark, tmp_path, dt.date(2025, 10, 20), dt.date(2025, 10, 20), ["CHES"], False, pad_days=7
    )
    rows = fct.collect()
    assert {r.mmsi for r in rows} == {2} and all(str(r.local_date) == "2025-10-20" for r in rows)
    assert not any(r.at_data_edge for r in rows)

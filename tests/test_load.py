"""The loader on a small made-up day served from a local folder. Run: pytest -q tests/test_load.py"""

import datetime as dt
from pathlib import Path

import duckdb
import pyarrow.parquet as pq
import pytest
import zstandard

from tenknots import load

DAY = dt.date(2025, 10, 1)
HEADER = ",".join(load.HEADER)
ROWS = [
    # inside the region, at 00:00:05 and 23:59:59 UTC
    "367000001,2025-10-01 00:00:05,-75.9,37.0,12.1,100,99,SHIP A,,CALL,70,0,200,30,9.5,70,A",
    "367000001,2025-10-01 23:59:59,-75.8,37.1,12.3,101,99,SHIP A,,CALL,70,0,200,30,9.5,70,A",
    "367000002,2025-10-01 12:00:00,-74.0,40.4,,,,,,,31,,25,8,,,B",
    # outside the region: Gulf of Mexico and Pacific
    "367000003,2025-10-01 12:00:00,-89.1,29.0,8.0,0,0,SHIP C,,,80,0,150,25,8.0,80,A",
    "367000004,2025-10-01 12:00:00,-122.4,37.8,0.0,0,0,SHIP D,,,60,0,90,20,4.0,60,A",
]


def write_day(root: Path, day: dt.date, rows=ROWS) -> Path:
    path = root / f"csv{day.year}" / f"ais-{day.isoformat()}.csv.zst"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (HEADER + "\n" + "\n".join(rows) + "\n").encode()
    path.write_bytes(zstandard.ZstdCompressor().compress(text))
    return path


@pytest.fixture
def src(tmp_path):
    root = tmp_path / "src"
    write_day(root, DAY)
    return root


def run(src, data, day=DAY):
    return load.run(day, day, data, base=src.as_uri(), min_bytes=10, min_free_gb=0)


def test_loads_region_with_utc_times(src, tmp_path):
    data = tmp_path / "data"
    assert run(src, data) == 0
    out = load.regional_path(data, DAY)
    t = pq.read_table(out)
    assert t.num_rows == 3
    assert str(t.schema.field("base_date_time").type) == "timestamp[us, tz=UTC]"
    con = duckdb.connect()
    con.sql("SET TimeZone = 'America/New_York'")
    first = con.execute(f"SELECT epoch(min(base_date_time)) FROM '{out}'").fetchall()[0][0]
    assert first == dt.datetime(2025, 10, 1, 0, 0, 5, tzinfo=dt.timezone.utc).timestamp()
    m = load.read_manifest(data)[DAY.isoformat()]
    assert m["status"] == "ok" and m["rows_total"] == "5" and m["rows_region"] == "3"
    assert m["min_time"].startswith("2025-10-01 00:00:05") and m["max_time"].startswith("2025-10-01 23:59:59")
    assert len(m["sha256"]) == 64
    assert not (data / "tmp" / "ais-2025-10-01.csv.zst").exists()


def test_running_twice_changes_nothing(src, tmp_path):
    data = tmp_path / "data"
    run(src, data)
    out = load.regional_path(data, DAY)
    before = (out.read_bytes(), (data / "manifest.csv").read_text())
    assert run(src, data) == 0
    assert (out.read_bytes(), (data / "manifest.csv").read_text()) == before


def test_truncated_file_is_rejected(src, tmp_path):
    data = tmp_path / "data"
    path = src / "csv2025" / "ais-2025-10-01.csv.zst"
    path.write_bytes(path.read_bytes()[:-20])
    assert run(src, data) == 1
    assert not load.regional_path(data, DAY).exists()
    assert load.read_manifest(data)[DAY.isoformat()]["status"].startswith("error")
    assert not list((data / "bronze").rglob("*.tmp"))


def test_small_file_is_rejected(src, tmp_path):
    data = tmp_path / "data"
    assert load.run(DAY, DAY, data, base=src.as_uri(), min_bytes=10_000, min_free_gb=0) == 1
    assert "minimum" in load.read_manifest(data)[DAY.isoformat()]["status"]


def test_missing_day_is_recorded(src, tmp_path):
    data = tmp_path / "data"
    assert run(src, data, dt.date(2025, 10, 2)) == 1
    assert load.read_manifest(data)["2025-10-02"]["status"] == "missing"


def test_national_copy_has_h3(tmp_path):
    root, day = tmp_path / "src", dt.date(2026, 1, 5)
    write_day(root, day, [r.replace("2025-10-01", "2026-01-05") for r in ROWS])
    data = tmp_path / "data"
    assert load.run(day, day, data, base=root.as_uri(), min_bytes=10, min_free_gb=0) == 0
    t = pq.read_table(load.national_path(data, day))
    assert t.num_rows == 5 and t.column("h3_5").null_count == 0
    import h3

    assert all(h3.get_resolution(h3.int_to_str(c)) == 5 for c in t.column("h3_5").to_pylist())


def test_check_reports_missing_and_odd_sizes(src, tmp_path, capsys):
    data = tmp_path / "data"
    run(src, data)
    assert load.check(DAY, DAY, data) == 0
    assert load.check(DAY, dt.date(2025, 10, 2), data) == 1
    assert "missing 2025-10-02" in capsys.readouterr().out


def test_pauses_when_disk_is_low(src, tmp_path):
    assert load.run(DAY, DAY, tmp_path / "data", base=src.as_uri(), min_bytes=10, min_free_gb=1e9) == 2
    assert not load.regional_path(tmp_path / "data", DAY).exists()


def test_manifest_update_keeps_rows_written_by_another_load(tmp_path):
    from tenknots.load import read_manifest, update_manifest

    stale = read_manifest(tmp_path)  # this load read the manifest before the other one finished
    update_manifest(tmp_path, {"date": "2026-01-02", "status": "ok"})  # the other load
    update_manifest(tmp_path, {"date": "2026-01-01", "status": "ok"}, stale)
    assert sorted(read_manifest(tmp_path)) == ["2026-01-01", "2026-01-02"]
    assert sorted(stale) == ["2026-01-01", "2026-01-02"]

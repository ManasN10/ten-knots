"""Helpers behind the weekly DAG. Run: pytest -q tests/test_schedule.py"""

import datetime as dt
import io

from tenknots import schedule

PAGE1 = """<EnumerationResults><Blobs>
<Blob><Name>csv2/csv2026/ais-2026-01-01.csv.zst</Name></Blob>
<Blob><Name>csv2/csv2026/ais-2026-01-02.csv.zst</Name></Blob>
<Blob><Name>csv2/csv2026/index.html</Name></Blob>
</Blobs><NextMarker>abc</NextMarker></EnumerationResults>"""
PAGE2 = """<EnumerationResults><Blobs>
<Blob><Name>csv2/csv2026/ais-2026-01-03.csv.zst</Name></Blob>
</Blobs><NextMarker /></EnumerationResults>"""


def test_listing_follows_pages_and_ignores_other_files():
    seen = []

    def opener(url):
        seen.append(url)
        return io.BytesIO((PAGE2 if "marker=abc" in url else PAGE1).encode())

    days = schedule.published_days(2026, opener=opener)
    assert days == {dt.date(2026, 1, 1), dt.date(2026, 1, 2), dt.date(2026, 1, 3)}
    assert len(seen) == 2


def test_missing_days_are_published_but_not_loaded(tmp_path):
    published = {dt.date(2025, 10, 1), dt.date(2025, 10, 2), dt.date(2026, 7, 1)}  # July is outside the season
    out = tmp_path / "bronze" / "date=2025-10-01" / "part-0.parquet"
    out.parent.mkdir(parents=True)
    out.write_bytes(b"x")
    (tmp_path / "manifest.csv").write_text("date,status\n2025-10-01,ok\n")
    assert schedule.missing_days(tmp_path, published=published) == [dt.date(2025, 10, 2)]


def test_freshness_fails_only_after_two_runs_in_a_row(tmp_path):
    a, b = dt.date(2026, 1, 1), dt.date(2026, 1, 2)
    assert schedule.stale(schedule.record_missing(tmp_path, [a, b])) == []
    counts = schedule.record_missing(tmp_path, [a])  # b got loaded in between
    assert counts == {"2026-01-01": 2}
    assert schedule.stale(counts) == ["2026-01-01"]


def test_affected_months_include_neighbouring_days():
    assert schedule.affected_months([dt.date(2025, 11, 30)]) == ["2025-11", "2025-12"]
    assert schedule.affected_months([dt.date(2025, 10, 1)]) == ["2025-10"]  # Sep 30 is outside the season

"""Helpers for the weekly pipeline (dags/ais_daily.py): what NOAA has published, what is missing here,
and how long a published day has stayed missing.

Kept out of the DAG file so they can be tested without Airflow.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from pathlib import Path

from tenknots import load

ROOT = Path(__file__).resolve().parents[1]
LIST_URL = "https://noaaocm.blob.core.windows.net/ais?restype=container&comp=list&prefix=csv2/csv{year}/"
SEASON = (dt.date(2025, 10, 1), dt.date(2026, 5, 31))
STATE = "missing_runs.json"


def parse_listing(xml: str) -> tuple[set[dt.date], str | None]:
    days = {
        dt.date.fromisoformat(d) for d in re.findall(r"<Name>csv2/csv\d{4}/ais-(\d{4}-\d\d-\d\d)\.csv\.zst</Name>", xml)
    }
    marker = re.search(r"<NextMarker>([^<]+)</NextMarker>", xml)
    return days, marker.group(1) if marker else None


def published_days(year: int, opener=urllib.request.urlopen) -> set[dt.date]:
    """Every daily file NOAA lists for one year (the listing comes in pages of up to 5,000)."""
    days, marker = set(), None
    while True:
        url = LIST_URL.format(year=year) + (f"&marker={marker}" if marker else "")
        with opener(url) as r:
            page, marker = parse_listing(r.read().decode("utf-8-sig"))
        days |= page
        if not marker:
            return days


def missing_days(data: Path, start: dt.date = SEASON[0], end: dt.date = SEASON[1], published=None) -> list[dt.date]:
    """Published days in [start, end] that are not loaded here."""
    if published is None:
        published = set().union(*(published_days(y) for y in range(start.year, end.year + 1)))
    manifest = load.read_manifest(data)
    return sorted(d for d in published if start <= d <= end and not load.is_done(data, d, manifest))


def record_missing(data: Path, still_missing: list[dt.date]) -> dict[str, int]:
    """Count, per day, how many runs in a row it has been published but missing. Loaded days drop out."""
    path = data / STATE
    old = json.loads(path.read_text()) if path.exists() else {}
    new = {str(d): old.get(str(d), 0) + 1 for d in still_missing}
    path.write_text(json.dumps(new, indent=1, sort_keys=True) + "\n")
    return new


def stale(counts: dict[str, int], runs: int = 2) -> list[str]:
    """Days missing for at least `runs` runs in a row."""
    return sorted(d for d, n in counts.items() if n >= runs)


def affected_months(days: list[dt.date]) -> list[str]:
    """Season months to rebuild: each loaded day plus one on each side (crossings span midnight)."""
    near = {d + dt.timedelta(days=k) for d in days for k in (-1, 0, 1)}
    return sorted({f"{d:%Y-%m}" for d in near if SEASON[0] <= d <= SEASON[1]})

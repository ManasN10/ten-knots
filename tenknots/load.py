"""Download NOAA daily ship-position files and keep the East Coast region as Parquet.

    python -m tenknots.load --start 2025-10-01 --end 2025-11-08
    python -m tenknots.load --start 2025-10-01 --end 2025-11-08 --dry-run
    python -m tenknots.load --start 2025-10-01 --end 2025-11-08 --check

Safe to run twice: a date already in the manifest as `ok`, with its output on disk, is skipped.
Every file is written under a temporary name and renamed at the end, so a crash never leaves half a file.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import os
import shutil
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import duckdb

BASE_URL = "https://noaaocm.blob.core.windows.net/ais/csv2"
MIN_BYTES = 100 * 1024 * 1024
MIN_FREE_GB = 15
NATIONAL = (dt.date(2026, 1, 1), dt.date(2026, 1, 30))
REGION = {"lat": (33.0, 42.2), "lon": (-79.0, -71.0)}
MANIFEST_FIELDS = [
    "date", "url", "bytes", "sha256", "rows_total", "rows_region", "min_time", "max_time", "status", "loaded_at",
]  # fmt: skip
COLUMNS = (
    "{'mmsi':'BIGINT', 'base_date_time':'TIMESTAMP', 'longitude':'DOUBLE', 'latitude':'DOUBLE', "
    "'sog':'DOUBLE', 'cog':'DOUBLE', 'heading':'INTEGER', 'vessel_name':'VARCHAR', 'imo':'VARCHAR', "
    "'call_sign':'VARCHAR', 'vessel_type':'INTEGER', 'status':'INTEGER', 'length':'INTEGER', "
    "'width':'INTEGER', 'draft':'DOUBLE', 'cargo':'INTEGER', 'transceiver':'VARCHAR'}"
)
HEADER = [
    "mmsi", "base_date_time", "longitude", "latitude", "sog", "cog", "heading", "vessel_name", "imo",
    "call_sign", "vessel_type", "status", "length", "width", "draft", "cargo", "transceiver",
]  # fmt: skip


class LoadError(RuntimeError):
    pass


def log(msg: str) -> None:
    print(f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ} {msg}", flush=True)


def dates(start: dt.date, end: dt.date) -> list[dt.date]:
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


def url_for(day: dt.date, base: str = BASE_URL) -> str:
    return f"{base}/csv{day.year}/ais-{day.isoformat()}.csv.zst"


def regional_path(data: Path, day: dt.date) -> Path:
    return data / "bronze" / f"date={day.isoformat()}" / "part-0.parquet"


def national_path(data: Path, day: dt.date) -> Path:
    return data / "bronze_national" / f"date={day.isoformat()}" / "part-0.parquet"


def is_national(day: dt.date) -> bool:
    return NATIONAL[0] <= day <= NATIONAL[1]


# ---------- manifest ----------


def read_manifest(data: Path) -> dict[str, dict]:
    path = data / "manifest.csv"
    if not path.exists():
        return {}
    with path.open() as f:
        return {r["date"]: r for r in csv.DictReader(f)}


def write_manifest(data: Path, rows: dict[str, dict]) -> None:
    path = data / "manifest.csv"
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        for key in sorted(rows):
            w.writerow({k: rows[key].get(k, "") for k in MANIFEST_FIELDS})
    os.replace(tmp, path)


def update_manifest(data: Path, row: dict, manifest: dict[str, dict] | None = None) -> None:
    """Set one day's row. Locks the file and re-reads it first, so loads running side by side (the weekly
    DAG runs two) never drop each other's rows."""
    import fcntl

    data.mkdir(parents=True, exist_ok=True)
    with open(data / "manifest.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = read_manifest(data)
        current[row["date"]] = row
        write_manifest(data, current)
    if manifest is not None:
        manifest.update(current)


def is_done(data: Path, day: dt.date, manifest: dict[str, dict]) -> bool:
    row = manifest.get(day.isoformat())
    if not row or row["status"] != "ok" or not regional_path(data, day).exists():
        return False
    return not is_national(day) or national_path(data, day).exists()


# ---------- download ----------


def download(url: str, dest: Path, min_bytes: int, tries: int = 3) -> None:
    """Fetch url to dest. Rejects short reads and files under min_bytes. A 404 is not retried."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=120) as r, part.open("wb") as f:
                expected = r.headers.get("Content-Length")
                shutil.copyfileobj(r, f, length=1 << 20)
            got = part.stat().st_size
            if expected is not None and int(expected) != got:
                raise LoadError(f"short read: {got} of {expected} bytes")
            if got < min_bytes:
                raise LoadError(f"file is {got} bytes, under the {min_bytes} minimum")
            os.replace(part, dest)
            return
        except urllib.error.HTTPError as e:
            part.unlink(missing_ok=True)
            if e.code == 404:
                raise LoadError("404: not published") from e
            err: Exception = e
        except (LoadError, OSError, urllib.error.URLError) as e:
            part.unlink(missing_ok=True)
            if isinstance(getattr(e, "reason", None), FileNotFoundError):  # file:// URLs, used in tests
                raise LoadError("404: not published") from e
            err = e
        if attempt < tries:
            wait = 5 * 2 ** (attempt - 1)
            log(f"  try {attempt} failed ({err}); waiting {wait}s")
            time.sleep(wait)
    raise LoadError(f"failed after {tries} tries: {err}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---------- convert ----------


def _source(raw: Path) -> str:
    return f"read_csv('{raw.as_posix()}', header = true, columns = {COLUMNS})"


def check_header(con: duckdb.DuckDBPyConnection, raw: Path) -> None:
    first = con.execute(f"SELECT * FROM read_csv('{raw.as_posix()}', header = false, all_varchar = true) LIMIT 1")
    rows = first.fetchall()
    if not rows:
        raise LoadError("file has no header row")
    got = [str(x).strip().lower() for x in rows[0]]
    if got != HEADER:
        raise LoadError(f"header differs from the column list: {got}")


def _h3_udf(con: duckdb.DuckDBPyConnection) -> None:
    import h3
    import pyarrow as pa

    def h3_5(lat, lon):  # no annotations: DuckDB evaluates them, and pyarrow is a local import
        cell = h3.latlng_to_cell
        out = [
            None if a is None or b is None else h3.str_to_int(cell(a, b, 5))
            for a, b in zip(lat.to_pylist(), lon.to_pylist())
        ]
        return pa.array(out, type=pa.uint64())

    con.create_function("h3_5", h3_5, ["DOUBLE", "DOUBLE"], "UBIGINT", type="arrow")


def convert(raw: Path, day: dt.date, data: Path) -> dict:
    """Write the regional Parquet (and national, in the benchmark range). Returns manifest numbers."""
    con = duckdb.connect()
    con.sql("SET TimeZone = 'UTC'")
    check_header(con, raw)
    total, tmin, tmax = con.execute(
        f"SELECT count(*), min(base_date_time), max(base_date_time) FROM {_source(raw)}"
    ).fetchall()[0]

    out = regional_path(data, day)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    (lat0, lat1), (lon0, lon1) = REGION["lat"], REGION["lon"]
    con.sql(f"""
        COPY (
          SELECT mmsi, base_date_time AT TIME ZONE 'UTC' AS base_date_time, * EXCLUDE (mmsi, base_date_time)
          FROM {_source(raw)}
          WHERE latitude BETWEEN {lat0} AND {lat1} AND longitude BETWEEN {lon0} AND {lon1}
          ORDER BY mmsi, base_date_time
        ) TO '{tmp.as_posix()}' (FORMAT parquet, COMPRESSION zstd)""")
    region = con.execute(f"SELECT count(*) FROM read_parquet('{tmp.as_posix()}')").fetchall()[0][0]

    if is_national(day):
        _h3_udf(con)
        nat = national_path(data, day)
        nat.parent.mkdir(parents=True, exist_ok=True)
        ntmp = nat.with_name(nat.name + ".tmp")
        con.sql(f"""
            COPY (
              SELECT mmsi, base_date_time AT TIME ZONE 'UTC' AS base_date_time, * EXCLUDE (mmsi, base_date_time),
                h3_5(latitude, longitude) AS h3_5
              FROM {_source(raw)}
              ORDER BY mmsi, base_date_time
            ) TO '{ntmp.as_posix()}' (FORMAT parquet, COMPRESSION zstd)""")
        os.replace(ntmp, nat)
    os.replace(tmp, out)
    con.close()
    return {"rows_total": total, "rows_region": region, "min_time": tmin, "max_time": tmax}


# ---------- one date ----------


def load_day(day: dt.date, data: Path, base: str, min_bytes: int, manifest: dict[str, dict]) -> dict:
    url = url_for(day, base)
    raw = data / "tmp" / Path(url).name
    row = {"date": day.isoformat(), "url": url, "loaded_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        if not raw.exists():  # a complete download only ever appears under its final name
            download(url, raw, min_bytes)
        row["bytes"] = raw.stat().st_size
        if row["bytes"] < min_bytes:
            raise LoadError(f"file is {row['bytes']} bytes, under the {min_bytes} minimum")
        row["sha256"] = sha256(raw)
        row.update(convert(raw, day, data))
        row["status"] = "ok"
        raw.unlink()
    except LoadError as e:
        row["status"] = "missing" if "404" in str(e) else f"error: {e}"
        raw.unlink(missing_ok=True)
    except duckdb.Error as e:
        row["status"] = f"error: unreadable file: {str(e).splitlines()[0][:200]}"
        raw.unlink(missing_ok=True)
    update_manifest(data, row, manifest)
    return row


def free_gb(path: Path) -> float:
    return shutil.disk_usage(path).free / 1e9


def run(
    start: dt.date, end: dt.date, data: Path, base: str = BASE_URL, min_bytes: int = MIN_BYTES,
    min_free_gb: float = MIN_FREE_GB,
) -> int:  # fmt: skip
    data.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(data)
    failed = 0
    for day in dates(start, end):
        if is_done(data, day, manifest):
            continue
        if free_gb(data) < min_free_gb:
            log(f"PAUSED: under {min_free_gb} GB free. Free space, then run again to continue.")
            return 2
        t0 = time.time()
        row = load_day(day, data, base, min_bytes, manifest)
        if row["status"] != "ok":
            failed += 1
        log(
            f"{day} {row['status']} rows_total={row.get('rows_total', '')} rows_region={row.get('rows_region', '')} "
            f"bytes={row.get('bytes', '')} {time.time() - t0:.0f}s free={free_gb(data):.0f}GB"
        )
    log(f"finished {start}..{end}: {failed} not ok")
    return 1 if failed else 0


def check(start: dt.date, end: dt.date, data: Path) -> int:
    """Report missing days and odd sizes (under 60% or over 160% of the median). Exit 1 if anything is off."""
    manifest = read_manifest(data)
    expected = dates(start, end)
    missing = [d for d in expected if not is_done(data, d, manifest)]
    ok = [manifest[d.isoformat()] for d in expected if d not in missing]
    sizes = [int(r["bytes"]) for r in ok]
    med = statistics.median(sizes) if sizes else 0
    odd = [r for r in ok if not 0.6 * med <= int(r["bytes"]) <= 1.6 * med]
    print(
        f"expected {len(expected)}, ok {len(ok)}, missing {len(missing)}, odd sizes {len(odd)}, median {med:,.0f} bytes"
    )
    for d in missing:
        print(f"  missing {d}: {manifest.get(d.isoformat(), {}).get('status', 'not attempted')}")
    for r in odd:
        print(f"  odd size {r['date']}: {int(r['bytes']):,} bytes ({int(r['bytes']) / med:.0%} of median)")
    return 1 if missing or odd else 0


def report(start: dt.date, end: dt.date, data: Path, out: Path) -> None:
    """Write a short markdown summary of what was loaded: rows read and kept, size, gaps, national copies."""
    manifest = read_manifest(data)
    expected = dates(start, end)
    ok = [manifest[d.isoformat()] for d in expected if is_done(data, d, manifest)]
    gaps = [d for d in expected if not is_done(data, d, manifest)]
    on, off = dt.date(2025, 11, 1), dt.date(2026, 5, 1)
    near = [d for d in gaps if min(abs((d - on).days), abs((d - off).days)) <= 5]
    disk = sum(f.stat().st_size for f in (data / "bronze").rglob("*.parquet"))
    nat = sorted((data / "bronze_national").glob("date=*/part-0.parquet"))
    nat_rows = nat_h3 = 0
    if nat:
        names = ", ".join(f"'{f.as_posix()}'" for f in nat)
        nat_rows, nat_h3 = duckdb.execute(f"SELECT count(*), count(h3_5) FROM read_parquet([{names}])").fetchall()[0]
    lines = [
        f"# Season data, {start} to {end}",
        "",
        f"Written by `python -m tenknots.load --start {start} --end {end} --report`.",
        "",
        "| | |",
        "|---|---|",
        f"| Daily files loaded | {len(ok)} of {len(expected)} |",
        f"| Positions read | {sum(int(r['rows_total']) for r in ok):,} |",
        f"| Positions kept (East Coast region) | {sum(int(r['rows_region']) for r in ok):,} |",
        f"| Downloaded | {sum(int(r['bytes']) for r in ok) / 1e9:.1f} GB compressed CSV |",
        f"| Regional Parquet on disk | {disk / 1e9:.1f} GB |",
        f"| National copies ({NATIONAL[0]} to {NATIONAL[1]}) | {len(nat)} days, {nat_rows:,} rows, "
        f"{nat_h3:,} with an H3 cell |",
        f"| Missing days | {', '.join(map(str, gaps)) or 'none'} |",
        f"| Missing within 5 days of a switch | {', '.join(map(str, near)) or 'none'} |",
        "",
    ]
    out.write_text("\n".join(lines))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=dt.date.fromisoformat, required=True)
    p.add_argument("--end", type=dt.date.fromisoformat, required=True)
    p.add_argument("--data", type=Path, default=Path("data"))
    p.add_argument("--base-url", default=BASE_URL)
    p.add_argument("--min-bytes", type=int, default=MIN_BYTES)
    p.add_argument("--min-free-gb", type=float, default=MIN_FREE_GB, help="pause below this much free disk")
    p.add_argument("--dry-run", action="store_true", help="list what would be downloaded")
    p.add_argument("--check", action="store_true", help="compare the manifest with the expected dates")
    p.add_argument("--report", type=Path, nargs="?", const=Path("docs/season_data.md"), help="write a summary")
    a = p.parse_args(argv)
    if a.report:
        report(a.start, a.end, a.data, a.report)
        return 0
    if a.check:
        return check(a.start, a.end, a.data)
    if a.dry_run:
        manifest = read_manifest(a.data)
        todo = [d for d in dates(a.start, a.end) if not is_done(a.data, d, manifest)]
        for d in todo:
            print(url_for(d, a.base_url), "(+ national)" if is_national(d) else "")
        print(f"{len(todo)} to download")
        return 0
    return run(a.start, a.end, a.data, a.base_url, a.min_bytes, a.min_free_gb)


if __name__ == "__main__":
    sys.exit(main())

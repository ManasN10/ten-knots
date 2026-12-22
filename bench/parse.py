"""Read the saved Spark event logs and write the benchmark table.  (make bench)

    python -m bench.parse

For each run (data/bench/logs/<query>_<layout>_<rep>/): data read, files read, rows read, run time, shuffle
written, spill, and longest task over median task in the busiest stage. Medians over repetitions go to
data/bench/results.csv and the table in docs/benchmark.md.
"""

from __future__ import annotations

import glob
import io
import json
import statistics
from pathlib import Path

import pandas as pd
import zstandard

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "bench"


def events(run_dir: Path):
    for f in sorted(glob.glob(str(run_dir / "eventlog_v2_*" / "events_*"))) + sorted(
        glob.glob(str(run_dir / "local-*"))
    ):
        with open(f, "rb") as fh:
            raw = zstandard.ZstdDecompressor().stream_reader(fh) if f.endswith(".zstd") else fh
            for line in io.TextIOWrapper(raw, encoding="utf-8"):
                yield json.loads(line)


def _plan_metrics(node: dict, out: dict) -> None:
    for m in node.get("metrics", []):
        out[m["accumulatorId"]] = m["name"]
    for child in node.get("children", []):
        _plan_metrics(child, out)


def parse_run(run_dir: Path) -> dict:
    bytes_read = rows_read = shuffle = spill = 0
    metric_names: dict[int, str] = {}
    driver: dict[int, int] = {}
    sql_times: dict[int, list] = {}
    tasks: dict[int, list[int]] = {}
    for e in events(run_dir):
        kind = e["Event"]
        if kind == "SparkListenerTaskEnd" and e.get("Task Metrics"):
            m = e["Task Metrics"]
            bytes_read += m.get("Input Metrics", {}).get("Bytes Read", 0)
            rows_read += m.get("Input Metrics", {}).get("Records Read", 0)
            shuffle += m.get("Shuffle Write Metrics", {}).get("Shuffle Bytes Written", 0)
            spill += m.get("Memory Bytes Spilled", 0) + m.get("Disk Bytes Spilled", 0)
            info = e["Task Info"]
            tasks.setdefault(e["Stage ID"], []).append(info["Finish Time"] - info["Launch Time"])
        elif kind.endswith("SparkListenerSQLExecutionStart") or kind.endswith(
            "SparkListenerSQLAdaptiveExecutionUpdate"
        ):
            _plan_metrics(e["sparkPlanInfo"], metric_names)
            if kind.endswith("Start"):
                sql_times.setdefault(e["executionId"], [e["time"], None])
        elif kind.endswith("SparkListenerSQLExecutionEnd"):
            sql_times.setdefault(e["executionId"], [None, None])[1] = e["time"]
        elif kind.endswith("SparkListenerDriverAccumUpdates"):
            for acc_id, value in e["accumUpdates"]:
                driver[acc_id] = driver.get(acc_id, 0) + value
    files = sum(v for k, v in driver.items() if metric_names.get(k) == "number of files read")
    file_bytes = sum(v for k, v in driver.items() if metric_names.get(k) == "size of files read")
    durations = [(end - start) / 1000 for start, end in sql_times.values() if start and end]
    busiest = max(tasks.values(), key=sum) if tasks else []
    skew = max(busiest) / statistics.median(busiest) if len(busiest) >= 2 and statistics.median(busiest) else 1.0
    wall = run_dir / "wall_seconds.txt"
    return {
        "seconds": max(durations) if durations else float("nan"),
        "wall_seconds": float(wall.read_text()) if wall.exists() else float("nan"),
        "mb_read": bytes_read / 1e6,
        "files_read": files,
        "mb_files": file_bytes / 1e6,
        "rows_read": rows_read,
        "shuffle_mb": shuffle / 1e6,
        "spill_mb": spill / 1e6,
        "skew": skew,
        "tasks_busiest_stage": len(busiest),
    }


def collect() -> pd.DataFrame:
    rows = []
    for d in sorted((BENCH / "logs").glob("*_*_*")):
        if not (d / "wall_seconds.txt").exists():
            continue
        query, layout, rep = d.name.split("_")
        rows.append({"query": query, "layout": layout, "rep": int(rep), **parse_run(d)})
    return pd.DataFrame(rows)


def summarize(runs: pd.DataFrame) -> pd.DataFrame:
    cols = ["seconds", "mb_read", "mb_files", "files_read", "rows_read", "shuffle_mb", "spill_mb", "skew"]
    s = runs.groupby(["query", "layout"])[cols].median()
    s["runs"] = runs.groupby(["query", "layout"]).size()
    return s.reset_index()


def main() -> int:
    runs = collect()
    if runs.empty:
        raise SystemExit("No runs in data/bench/logs. Run `python -m bench.run` first.")
    runs.to_csv(BENCH / "runs.csv", index=False)
    s = summarize(runs)
    s.to_csv(BENCH / "results.csv", index=False)
    from bench import report

    report.write(s, runs)
    print(s.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

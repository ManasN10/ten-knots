"""Write docs/benchmark.md and its chart from the parsed results. Called by bench.parse."""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "data" / "bench"
DOCS = ROOT / "docs"
QUERIES = {"Q1": "one port's corridor, one day", "Q2": "one port's corridor, all days",
           "Q3": "one ship, all days", "Q4": "full crossing job, four ports"}  # fmt: skip
LAYOUTS = {"A": "by date, unsorted", "B": "by date, sorted by ship and time", "C": "by date, sorted by H3 cell"}


def busiest_cells(n: int = 10) -> pd.DataFrame:
    import duckdb
    import h3

    p = json.loads((BENCH / "params.json").read_text())
    days = pd.date_range(p["start"], p["end"]).date
    files = [ROOT / "data" / "bronze_national" / f"date={d}" / "part-0.parquet" for d in days]
    names = ", ".join(f"'{f.as_posix()}'" for f in files if f.exists())
    d = duckdb.sql(f"SELECT h3_5, count(*) AS n FROM read_parquet([{names}]) GROUP BY 1 ORDER BY 2 DESC LIMIT {n}").df()
    d["center"] = [", ".join(f"{x:.2f}" for x in h3.cell_to_latlng(h3.int_to_str(int(c)))) for c in d.h3_5]
    return d


def write(s: pd.DataFrame, runs: pd.DataFrame) -> None:
    p = json.loads((BENCH / "params.json").read_text())
    q = s[s["query"].isin(QUERIES)]
    t = q.pivot(index="query", columns="layout", values="seconds")
    mb = q.pivot(index="query", columns="layout", values="mb_read")
    rel = t.div(t["A"], axis=0)
    score = rel.apply(lambda c: math.exp(c.map(math.log).mean()))
    winner = score.idxmin()
    slower = t[winner] / t.min(axis=1)
    worst_q = slower.idxmax()
    best_there = t.loc[worst_q].idxmin()
    vs_a = rel[winner]
    lost_to_a = [x for x in vs_a.index if vs_a[x] > 1.0]

    # chart: run time and data read, per query and layout
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    colors = {"A": "#9ca3af", "B": "#6b7280", "C": "#1d4ed8"}
    for ax, frame, label in [(axes[0], t, "seconds (median)"), (axes[1], mb, "MB read (median)")]:
        x = range(len(frame.index))
        for i, lay in enumerate(frame.columns):
            ax.bar([k + (i - 1) * 0.27 for k in x], frame[lay], width=0.27, color=colors.get(lay, "#000"), label=lay)
        ax.set_xticks(list(x), frame.index)
        ax.set_ylabel(label)
        ax.set_yscale("log")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(frameon=False, title="layout")
    axes[0].set_title(f"Layout {winner} is fastest overall; {worst_q} is where it loses", loc="left", fontsize=10)
    fig.tight_layout()
    (DOCS / "img").mkdir(parents=True, exist_ok=True)
    for ext in ("png", "svg"):
        fig.savefig(DOCS / "img" / f"benchmark.{ext}", dpi=140)
    plt.close(fig)

    days = len(pd.date_range(p["start"], p["end"]))

    def fmt_row(r):
        cells = [r["query"], r["layout"], f"{r['seconds']:.2f}", f"{r['mb_read']:.0f}", f"{r['mb_files']:.0f}",
                 f"{r['files_read']:.0f}",
                 f"{r['rows_read']:,.0f}", f"{r['shuffle_mb']:.0f}", f"{r['spill_mb']:.0f}", f"{r['skew']:.1f}",
                 str(r["runs"])]  # fmt: skip
        return "| " + " | ".join(cells) + " |"

    days = len(pd.date_range(p["start"], p["end"]))
    slept = sorted({d.name.rsplit("_", 1)[0] if d.name.count("_") == 3 else d.name
                    for d in (BENCH / "slept").glob("*") if d.is_dir()})  # fmt: skip
    lines = [
        "# Storage benchmark",
        "",
        "Written by `make bench` from the saved Spark event logs (`data/bench/logs/`).",
        "",
        *(
            [
                f"**Test run on {days} days only.** It checks the scripts and the parser end to end. The 30-day run "
                "(`make bench-run`) has not been done yet, so these numbers are not the result."
            ]
            if days < 30
            else []
        ),
        *(
            [
                "",
                f"**{len(slept)} runs redone.** The laptop slept during them, so Spark's wall-clock timings included "
                "the sleep. They were set aside (`data/bench/slept/`) and run again after the others, so those "
                f"repetitions are out of their random order: {', '.join(slept)}.",
            ]
            if slept
            else []
        ),
        "",
        f"**Data:** the national copy, {p['start']} to {p['end']} ({days} days). "
        "Same rows in every layout, Parquet with zstd, one file per day (a day is about 80 MB, under the "
        "128-256 MB target), 8 MB row groups so statistics can skip inside a file.",
        "",
        "| Layout | Files are |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in LAYOUTS.items()],
        "",
        f"**Runs:** layouts in random order, each run a fresh Spark process on this laptop (local mode). Median of "
        f"{', '.join(f'{k} {v}' for k, v in runs.groupby('query').rep.nunique().items())} runs.",
        "",
        "| Query | Layout | Seconds | MB read | MB in files opened | Files read | Rows read | Shuffle MB | Spill MB "
        "| Longest/median task | Runs |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
        *[fmt_row(r) for _, r in s.iterrows()],
        "",
        "*MB read* is what Spark actually read from disk (task input bytes); *MB in files opened* is the total size "
        "of the files the scan touched. The gap is what Parquet skipped: unused columns, and row groups whose "
        "min/max statistics ruled them out. That skipping is what sorting buys.",
        "",
        "![Benchmark](img/benchmark.png)",
        "",
        "## What it says",
        "",
        f"Layout {winner} wins overall: its run time is {score[winner]:.2f} times layout A's on average across "
        f"Q1 to Q4 (geometric mean). "
        f"{worst_q} ({QUERIES[worst_q]}) is where it loses most: {t.loc[worst_q, winner]:.2f} s against "
        f"{t.loc[worst_q, best_there]:.2f} s for layout {best_there}"
        + (f", and it is slower than the unsorted layout A on {', '.join(lost_to_a)}. " if lost_to_a else ". ")
        + f"If most queries asked for one ship rather than one place, layout {t.loc['Q3'].idxmin()} would be the "
        "better choice; if both matter, keep one copy in each order.",
        "",
        "## Skew",
        "",
        "Ships can't cause skew: one position a minute caps a ship at 43,200 rows in 30 days. Places can.",
        "",
    ]
    try:
        cells = busiest_cells()
        lines += ["| H3 cell (res 5) | Center (lat, lon) | Positions |", "|---|---|---|"]
        lines += [f"| {int(r.h3_5):x} | {r.center} | {int(r.n):,} |" for r in cells.itertuples()]
        lines.append("")
    except Exception as e:  # noqa: BLE001
        lines += [f"(busiest cells not computed: {e})", ""]
    sk = s[s["query"].isin(["S1", "S2"])].set_index("query")
    if not sk.empty:
        lines += [
            "A window function per cell on layout C, after two ways of spreading cells over 64 tasks:",
            "",
            "| Repartition | Seconds | Longest/median task |",
            "|---|---|---|",
            *[
                f"| {'by cell (hash)' if k == 'S1' else 'by cell range'} | {r['seconds']:.2f} | {r['skew']:.1f} |"
                for k, r in sk.iterrows()
            ],  # fmt: skip
            "",
            "Spark's adaptive skew handling splits skewed partitions in joins only. It does nothing for a window "
            "function partitioned by cell, so one busy cell still lands in one task.",
            "",
        ]
    eng = BENCH / "engines.csv"
    if eng.exists():
        e = pd.read_csv(eng)
        lines += ["## DuckDB against Spark", "", "Regional load (read daily CSV, keep the East Coast, write Parquet), "
                  "same machine, same input files.", "", "| Days | DuckDB seconds | Spark seconds | Faster |",
                  "|---|---|---|---|"]  # fmt: skip
        for r in e.itertuples():
            lines.append(f"| {r.days} | {r.duckdb_seconds:.1f} | {r.spark_seconds:.1f} | "
                         f"{'DuckDB' if r.duckdb_seconds < r.spark_seconds else 'Spark'} |")  # fmt: skip
        lines.append("")
        notes = BENCH / "engines_note.md"
        if notes.exists():
            lines += [notes.read_text().strip(), ""]
    (DOCS / "benchmark.md").write_text("\n".join(lines))
    res = DOCS / "results"
    res.mkdir(parents=True, exist_ok=True)
    shutil.copy(BENCH / "results.csv", res / "benchmark_results.csv")
    if eng.exists():
        shutil.copy(eng, res / "engines.csv")

"""Trace every number in README.md and site/index.html to a file the code wrote (piece 4, step 7).

    python -m tenknots.audit      # docs/audit_numbers.md; exit 1 if any number is unexplained

A number is traced if it appears, rounded the way the text shows it, among the values in the result files.
Numbers that are part of the question or quoted from elsewhere (the rule's 10 knots, the 2017 study, dates) are
listed in KNOWN with their reason. Everything else is reported as unexplained.
"""

from __future__ import annotations

import csv
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [
    *sorted((ROOT / "docs" / "results").glob("*.json")),
    *sorted((ROOT / "docs" / "results").glob("*.csv")),
    *sorted((ROOT / "docs").glob("*.json")),
]
KNOWN = {
    "10": "the rule's speed limit",
    "20": "the 20-nautical-mile comparison length and zone edge",
    "33": "2017 study (NOAA 2020), the implied minutes; quoted",
    "78": "NOAA's 2018-2019 share under 10 knots; quoted",
    "13.1": "2017 study, container ships before; quoted",
    "9.0": "2017 study, container ships after; quoted",
    "5": "the 5-knot outside rule (DESIGN.md amendment)",
    "2": "the under-2-knots crawl flag (DESIGN.md amendment)",
    "600": "crawl flag in minutes per 20 nm (DESIGN.md amendment)",
    "30": "the planted effect in the made-up season",
    "80": "power in the gate (DESIGN.md)",
    "95": "interval level (DESIGN.md)",
    "12": "gate limit (DESIGN.md)",
    "224.105": "the rule's citation, 50 CFR 224.105",
    "50": "the rule's citation, 50 CFR",
    "1": "a date or a count of one",
    "3": "three days or three layouts",
    "4": "a step count",
    "6": "the 6 SQL steps",
    "3.12": "software requirement (Python)",
    "3.13": "software requirement (Python)",
    "17": "software requirement (Java)",
    "21": "software requirement (Java)",
}
YEAR = re.compile(r"^(19|20)\d\d$")


def strings(v) -> set[str]:
    out = set()
    try:
        x = float(v)
    except (TypeError, ValueError):
        return out
    if x != x:
        return out
    for y in (x, abs(x), x * 100, abs(x) * 100):
        for d in (0, 1, 2, 3):
            out |= {f"{y:.{d}f}", f"{y:,.{d}f}"}
    return out


def values() -> dict[str, str]:
    found: dict[str, str] = {}

    def walk(o, src):
        if isinstance(o, dict):
            for v in o.values():
                walk(v, src)
        elif isinstance(o, list):
            for v in o:
                walk(v, src)
        else:
            for s in strings(o):
                found.setdefault(s, src)
            if isinstance(o, str):
                for n in re.findall(r"-?\d[\d,]*\.?\d*", o):
                    for s in strings(n.replace(",", "")):
                        found.setdefault(s, src)

    for f in SOURCES:
        src = str(f.relative_to(ROOT))
        if f.suffix == ".json":
            walk(json.loads(f.read_text()), src)
        else:
            with f.open() as h:
                for row in csv.DictReader(h):
                    walk(list(row.values()), src)
    return found


def numbers(text: str) -> list[tuple[str, str]]:
    text = text.replace("−", "-")
    out = []
    for m in re.finditer(r"(?<![\w.#/-])-?\d[\d,]*(?:\.\d+)?", text):
        n = m.group().rstrip(",")
        line = text[max(0, m.start() - 50) : m.end() + 30].replace("\n", " ")
        out.append((n, line))
    return out


def page_text() -> str:
    t = (ROOT / "site" / "index.html").read_text()
    t = re.sub(r"<style>.*?</style>", "", t, flags=re.S)
    t = re.sub(r"<(img|a)[^>]*>", " ", t)
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


def readme_text() -> str:
    t = (ROOT / "README.md").read_text()
    t = re.sub(r"```.*?```", "", t, flags=re.S)  # commands
    t = re.sub(r"`[^`]*`", "", t)  # file names and code
    t = re.sub(r"\]\([^)]*\)", "]", t)  # link targets
    return t


def main() -> int:
    found = values()
    rows, bad = [], 0
    for name, text in [("README.md", readme_text()), ("site/index.html", page_text())]:
        seen = set()
        for n, ctx in numbers(text):
            key = n.lstrip("-")
            if (name, key) in seen:
                continue
            seen.add((name, key))
            if YEAR.match(key.replace(",", "")) or re.match(r"^\d{4}-\d\d", ctx[ctx.find(n) :]):
                continue
            if n in found or key in found:
                rows.append((name, n, found.get(n) or found[key], ""))
            elif key in KNOWN:
                rows.append((name, n, "", KNOWN[key]))
            else:
                bad += 1
                rows.append((name, n, "UNEXPLAINED", ctx.strip()))
    lines = [
        "# Number trace",
        "",
        "Written by `python -m tenknots.audit`: every number in `README.md` and `site/index.html`, and the file it",
        "comes from. Years and dates are skipped. This shows each number appears, rounded as printed, in a result",
        "file; it does not show it is the right value in that file. The headline numbers are also built straight",
        "from named fields by `tenknots.readme` and `tenknots.site`, which is the stronger check.",
        "",
        f"**{len(rows)} numbers, {bad} unexplained.**",
        "",
        "| Where | Number | Source file | Note |",
        "|---|---|---|---|",
        *[f"| {a} | {b} | {c} | {d.replace('|', '/')} |" for a, b, c, d in rows],
        "",
    ]
    (ROOT / "docs" / "audit_numbers.md").write_text("\n".join(lines))
    for a, b, c, d in rows:
        if c == "UNEXPLAINED":
            print(f"{a}: {b}  …{d}…")
    print(f"{len(rows)} numbers, {bad} unexplained")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

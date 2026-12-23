# Window crossings

Written by `python -m tenknots.windows --report`. Local Spark, the same `sql/crossings.sql`, each window in one run with up to 7 extra days loaded on each side where data exists. Only crossings dated inside the window are kept.

Counts only: rule-on rows are saved in `data/silver_windows/` and read only by the season estimate, after the DESIGN.md amendment is committed and pushed.

| Window | Port | Crossings | Cargo | At a data edge | First day | Last day |
|---|---|---|---|---|---|---|
| on_switch | CHES | 1,435 | 786 | 0 | 2025-10-01 | 2025-11-08 |
| on_switch | DELB | 1,040 | 353 | 7 | 2025-10-01 | 2025-11-08 |
| on_switch | MORE | 342 | 39 | 0 | 2025-10-01 | 2025-11-08 |
| on_switch | NYNJ | 1,400 | 635 | 1 | 2025-10-01 | 2025-11-08 |
| off_switch | CHES | 2,230 | 1,311 | 4 | 2026-04-01 | 2026-05-31 |
| off_switch | DELB | 1,561 | 620 | 7 | 2026-04-01 | 2026-05-31 |
| off_switch | MORE | 445 | 57 | 0 | 2026-04-01 | 2026-05-31 |
| off_switch | NYNJ | 1,894 | 952 | 0 | 2026-04-01 | 2026-05-31 |

# Season gate: rule-off rows only

Written by `python -m tenknots.season_result --gate`. Chesapeake cargo. Rule-off days only (October and May), read through a filter that never loads a rule-on row. Noise numbers only. The 2026 rows were recorded before the amendment; the 2024 rows before any 2024 rule-on row was read.

| Specification | 5-knot outside rule | Rule-off crossings | Smallest detectable effect | Cutoff | Day swing sd | Crossing noise sd |
|---|---|---|---|---|---|---|
| April-May alone (main) | yes | 672 | 15.4 | 2.62 | 5.1 | 5.7 |
| April-May alone (main) | no | 697 | 16.6 | 2.41 | 2.8 | 9.6 |
| Both windows pooled (secondary) | yes | 1281 | 10.2 | 2.54 | 4.1 | 6.2 |
| Both windows pooled (secondary) | no | 1347 | 15.1 | 2.47 | 4.6 | 11.1 |
| October-November alone | yes | 609 | 16.0 | 3.14 | 3.2 | 6.6 |
| October-November alone | no | 650 | 27.8 | 2.87 | 6.2 | 12.4 |
| April-May 2024 alone (extension) | yes | 579 | 29.4 | 2.58 | 0.0 | 7.8 |
| April-May 2024 alone (extension) | no | 594 | 35.6 | 2.58 | 0.0 | 9.5 |
| April-May 2024 and 2026 pooled (extension) | yes | 1251 | 9.9 | 2.36 | 1.7 | 6.6 |
| April-May 2024 and 2026 pooled (extension) | no | 1291 | 13.5 | 2.33 | 0.8 | 9.6 |

**Decision rule (DESIGN.md), applied to April-May alone with the 5-knot rule:** 15.4 minutes, so **continue, and add April and May 2024**.

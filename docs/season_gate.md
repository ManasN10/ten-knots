# Season gate: rule-off rows only

Written by `python -m tenknots.season_result --gate`. Chesapeake cargo. Rule-off days only (October and May), read through a filter that never loads a rule-on row. Noise numbers only: no rule-on result exists yet.

| Specification | 5-knot outside rule | Rule-off crossings | Smallest detectable effect | Cutoff | Day swing sd | Crossing noise sd |
|---|---|---|---|---|---|---|
| April-May alone (main) | yes | 672 | 15.4 | 2.62 | 5.1 | 5.7 |
| April-May alone (main) | no | 697 | 16.6 | 2.41 | 2.8 | 9.6 |
| Both windows pooled (secondary) | yes | 1281 | 10.2 | 2.54 | 4.1 | 6.2 |
| Both windows pooled (secondary) | no | 1347 | 15.1 | 2.47 | 4.6 | 11.1 |
| October-November alone | yes | 609 | 16.0 | 3.14 | 3.2 | 6.6 |
| October-November alone | no | 650 | 27.8 | 2.87 | 6.2 | 12.4 |

**Decision rule (DESIGN.md), applied to April-May alone with the 5-knot rule:** 15.4 minutes, so **continue, and add April and May 2024**.

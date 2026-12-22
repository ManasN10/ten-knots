# Incidents

Things that really went wrong while building this, what caused them, and what catches them now.

| Date | Problem | What went wrong | What catches it now |
|---|---|---|---|
| 2026-12-21 | Laptop time zone | Every time shifted by 5 hours with no error when naive timestamps went into Spark | `test_00`, `test_11` |
| 2026-12-21 | Two positions in one minute | Division by zero stopped the job | `test_03` |
| 2026-12-21 | Ships that anchor between the bands | They vanished from the results | `test_04` |
| 2026-12-21 | Zone edge drawn as a straight north-south line | 12% of the Chesapeake zone was on the wrong side | `test_13`, `test_14` |
| 2026-12-21 | Seasonal drift read as a rule effect | Intervals held the truth only about 80% of the time | The slope in `inference.py`, `test_recovers_planted_effect` |
| 2026-12-22 | Spark worker on a different Python | 14 of 18 crossing tests failed with `PYTHON_VERSION_MISMATCH`: Spark's workers started the system Python 3.14 while the tests ran on 3.12 | `tests/conftest.py` and the Makefile pin `PYSPARK_PYTHON` to the running interpreter |
| 2026-12-22 | Disk guard on a small machine | The loader pauses below 15 GB free. GitHub's runner has less, so 7 loader tests failed in the first CI run | `--min-free-gb`; tests and the sample turn the guard off, and `test_pauses_when_disk_is_low` checks it still works |
| 2026-12-22 | A filter no test guarded | Removing the one-position-per-minute filter on purpose (pull request #1) left all 18 crossing tests passing: `test_03` adds one duplicate, and the totals come out the same either way | `test_one_position_per_ship_per_minute` checks the staging step directly; CI failed on the break and passed on the fix |

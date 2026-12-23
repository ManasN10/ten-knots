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
| 2026-12-22 | Ships anchored for days at the edge of the data | Running the season month by month gave 7 rows (4 ships) that differ from the first-window run: a ship anchored in the corridor across the end of the loaded data gets its "crossing" cut at a different place in each run | `at_data_edge` marks crossings within an hour of where the loaded data starts or stops; `test_crossing_cut_by_the_end_of_the_data_is_flagged` |
| 2026-12-23 | Laptop asleep during benchmark runs | The laptop slept part of the time while the 30-day storage benchmark ran on battery. Spark's timings use the wall clock, which counts the sleep, so 4 runs looked 3 to 40 times slower than they were | `bench/run.py` compares the wall clock with the steady clock, sets aside any run the machine slept through and runs it again; `test_run_the_machine_slept_through_is_caught` |
| 2026-12-23 | Excluded days still counted as noise | `inference.gate()` took excluded days out of the simulated design but still measured the noise on them, so leaving out a wild day changed nothing. Found while checking why October's detectable effect was 41.4; no published number used `gate()` with excluded days | `test_gate_measures_noise_without_the_excluded_days` |
| 2026-12-23 | A gate table with no rows | The season code checked for Spark's `_SUCCESS` marker to see whether a window was built. Spark here writes none, so every window looked missing and the 2024 gate run wrote, and pushed, a table with no rows (`035984f`). Fixed in the next commit | `test_a_window_counts_as_built_from_its_parquet_files` |

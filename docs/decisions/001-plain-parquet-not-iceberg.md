# 001. Plain Parquet instead of Iceberg

**Decision.** Store every layer (bronze, silver, gold) as plain Parquet files, partitioned by date or zone.

**Why.** NOAA publishes one file per day and never edits it here. Each day is written once, under a temporary
name, then renamed, so a crash never leaves half a file. One job writes each table. Nothing needs old
versions, row-level updates, or two writers at once, which is what a table format like Iceberg is for.

**Cost of the choice.** No time travel and no schema history. A rerun replaces a partition outright.

**Revisit when.** Two jobs write the same table, or old versions of a table are needed.

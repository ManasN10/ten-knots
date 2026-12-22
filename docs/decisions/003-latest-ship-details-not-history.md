# 003. Latest ship details instead of a history table

**Decision.** Keep one row per ship with its most recent details (length, type). No slowly changing history
table (SCD type 2).

**Why.** NOAA corrects ship details after the fact, so a ship's length can differ between daily files. A
history table would record those corrections as if the ship had really changed on that date. With no
registry that gives real change dates, the latest value is the best value. Each crossing also keeps the
type and length it reported at the time.

**Revisit when.** A ship registry with real effective dates is added.

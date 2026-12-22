# 002. dbt tests instead of Elementary

**Decision.** Check the warehouse with dbt's own tests and model contracts. No data-observability add-on.

**Why.** There are a handful of tables, loaded in batches that rarely change. dbt tests (not null, unique,
accepted values, relationships, value ranges) and contracts on column types catch the failures that matter
here. An observability tool adds anomaly history and dashboards that a few stable tables don't need.

**Revisit when.** There are more than about 30 models, or loads run daily and drift over time matters.

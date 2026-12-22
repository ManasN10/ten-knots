-- The Spark crossing table exactly as written, so later models (and their unit tests) read a dbt relation.
SELECT * FROM {{ source('spark', 'fct_zone_crossing') }}

-- dbt's local day for each crossing must equal the one Spark assigned.
SELECT crossing_id, local_date, spark_local_date
FROM {{ ref('stg_zone_crossing') }}
WHERE local_date <> spark_local_date

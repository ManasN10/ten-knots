-- dbt must keep every crossing Spark wrote, and add none.
SELECT n_spark, n_dbt
FROM (SELECT COUNT(*) AS n_spark FROM {{ source('spark', 'fct_zone_crossing') }})
CROSS JOIN (SELECT COUNT(*) AS n_dbt FROM {{ ref('fct_zone_crossing') }})
WHERE n_spark <> n_dbt

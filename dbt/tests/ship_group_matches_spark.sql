SELECT crossing_id, vessel_type, ship_group, spark_ship_group
FROM {{ ref('stg_zone_crossing') }}
WHERE ship_group <> spark_ship_group

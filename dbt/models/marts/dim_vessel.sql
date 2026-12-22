-- One ship (MMSI): its latest reported details, when it was first and last seen, and how many different
-- lengths it reported (more than one usually means a changed or shared MMSI).
SELECT
  mmsi,
  arg_max(vessel_type, started_at) AS vessel_type,
  arg_max(ship_group, started_at) AS ship_group,
  arg_max(length_m, started_at) AS length_m,
  MIN(started_at) AS first_seen_at,
  MAX(ended_at) AS last_seen_at,
  COUNT(DISTINCT length_m) AS lengths_reported,
  COUNT(*) AS crossings
FROM {{ ref('stg_zone_crossing') }}
GROUP BY mmsi

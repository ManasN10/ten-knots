-- One port: the zone centre, COLREGS line, and when the rule switched on and off (UTC).
SELECT
  zone_id,
  lat0, lon0, lat_a, lon_a, lat_b, lon_b,
  CAST(on_utc AS TIMESTAMP) AT TIME ZONE 'UTC' AS rule_on_at,
  CAST(off_utc AS TIMESTAMP) AT TIME ZONE 'UTC' AS rule_off_at,
  line_status
FROM {{ source('ref', 'zones') }}

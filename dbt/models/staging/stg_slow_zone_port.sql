-- One slow zone and one port whose outside band it overlaps.
SELECT
  name || ' ' || CAST(effective_start AS VARCHAR) AS slow_zone_id,
  zone_id,
  band_share_covered
FROM {{ source('ref', 'slow_zone_overlap') }}

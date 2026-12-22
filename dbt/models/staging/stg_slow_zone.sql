-- One voluntary slow zone, as announced by NOAA (data_ref/slow_zones.csv).
SELECT
  name || ' ' || CAST(effective_start AS VARCHAR) AS slow_zone_id,
  name,
  north, south, east, west,
  CAST(effective_start AS DATE) AS effective_start,
  CAST(effective_end AS DATE) AS effective_end,
  CAST(NULLIF(CAST(announced_at AS VARCHAR), '') AS TIMESTAMP) AS announced_at,
  -- counting starts on the day it was announced; if that is unknown, on the day it took effect
  COALESCE(CAST(CAST(NULLIF(CAST(announced_at AS VARCHAR), '') AS TIMESTAMP) AS DATE), CAST(effective_start AS DATE)) AS counts_from,
  source_url
FROM {{ source('ref', 'slow_zones') }}

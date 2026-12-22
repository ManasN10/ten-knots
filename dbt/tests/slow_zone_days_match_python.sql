-- dbt's slow-zone day flag must agree with the Python calendar (tenknots.slow_zones), counting from announcement.
SELECT c.crossing_id, c.zone_id, c.local_date, c.is_slow_zone_day, k.status
FROM {{ ref('fct_zone_crossing') }} c
JOIN {{ source('ref', 'slow_zone_calendar') }} k
  ON k.zone_id = c.zone_id AND CAST(k.local_date AS DATE) = c.local_date
WHERE c.is_slow_zone_day <> (k.status = 'excluded')

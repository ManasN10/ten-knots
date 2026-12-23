-- One crossing, with whether an announced voluntary slow zone covered that port's outside band that day,
-- and whether it crawled (under 2 knots on average in either band).
WITH slow_days AS (
  SELECT DISTINCT p.zone_id, CAST(d AS DATE) AS local_date
  FROM {{ ref('stg_slow_zone_port') }} p
  JOIN {{ ref('stg_slow_zone') }} s USING (slow_zone_id)
  CROSS JOIN range(s.counts_from, s.effective_end + INTERVAL 1 DAY, INTERVAL 1 DAY) AS t(d)
)
SELECT
  c.crossing_id,
  c.zone_id,
  c.mmsi,
  c.crossing_no,
  c.ship_group,
  c.vessel_type,
  c.length_m,
  c.is_inbound,
  c.started_at,
  c.ended_at,
  c.local_date,
  c.rule_on,
  c.near_switch,
  s.local_date IS NOT NULL AS is_slow_zone_day,
  COALESCE(c.in_minutes_per_20nm > {{ var('slow_crawl_minutes') }}
    OR c.out_minutes_per_20nm > {{ var('slow_crawl_minutes') }}, FALSE) AS is_slow_crawl,
  c.stopped_minutes,
  c.in_knots,
  c.in_knots_by_distance,
  c.in_minutes_per_20nm,
  c.in_share_nm_over_10,
  c.out_knots,
  c.out_knots_by_distance,
  c.out_minutes_per_20nm
FROM {{ ref('stg_zone_crossing') }} c
LEFT JOIN slow_days s USING (zone_id, local_date)

-- One port, ship group and local day: crossings, the inside-minus-outside gap in minutes per 20 nm
-- (the outcome of the main estimate), average waves, and whether the day is left out.
WITH waves AS (
  SELECT local_date, AVG(wave_height_m) AS wave_height_m FROM {{ ref('stg_waves') }} GROUP BY local_date
)
SELECT
  c.zone_id,
  c.ship_group,
  c.local_date,
  ANY_VALUE(c.rule_on) AS rule_on,
  COUNT(*) AS crossings,
  AVG(c.in_minutes_per_20nm - c.out_minutes_per_20nm) AS avg_gap_minutes_per_20nm,
  AVG(c.in_knots - c.out_knots) AS avg_gap_knots,
  -- buoy 44099 sits off the Chesapeake; other ports get no wave value
  CASE WHEN c.zone_id = 'CHES' THEN ANY_VALUE(w.wave_height_m) END AS wave_height_m,
  BOOL_OR(c.is_slow_zone_day) AS is_excluded
FROM {{ ref('fct_zone_crossing') }} c
LEFT JOIN waves w USING (local_date)
WHERE NOT c.near_switch
GROUP BY c.zone_id, c.ship_group, c.local_date

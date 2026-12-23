-- One estimate, loaded from effects_all.csv: the first window as published, and the season (DESIGN.md amendment).
SELECT
  CAST(analysis AS VARCHAR) || ' ' || CAST(spec AS VARCHAR) || ' ' || CAST(zone AS VARCHAR) || ' '
    || CAST(name AS VARCHAR) || ' ' || CAST("group" AS VARCHAR) || ' '
    || CASE WHEN CAST(five_knot_rule AS BOOLEAN) THEN '5kn' ELSE 'all' END AS effect_id,
  CAST(analysis AS VARCHAR) AS analysis,
  CAST(spec AS VARCHAR) AS spec,
  CAST(zone AS VARCHAR) AS zone_id,
  CAST(five_knot_rule AS BOOLEAN) AS five_knot_rule,
  CAST(name AS VARCHAR) AS name,
  CAST("group" AS VARCHAR) AS ship_group,
  CAST(outcome AS VARCHAR) AS outcome,
  CAST(unit AS VARCHAR) AS unit,
  CAST("window" AS VARCHAR) AS estimate_window,
  CAST(effect AS DOUBLE) AS effect,
  CAST(low AS DOUBLE) AS low,
  CAST(high AS DOUBLE) AS high,
  CAST(cutoff AS DOUBLE) AS cutoff,
  CAST(days AS INTEGER) AS days,
  CAST(days_on AS INTEGER) AS days_on,
  CAST(detectable AS DOUBLE) AS detectable,
  CAST(sd_day AS DOUBLE) AS sd_day,
  CAST(sd_noise AS DOUBLE) AS sd_noise,
  CAST(crossings AS INTEGER) AS crossings,
  CAST(note AS VARCHAR) AS note
FROM {{ source('gold', 'effects') }}

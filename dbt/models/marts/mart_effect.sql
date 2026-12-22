-- One estimate, loaded from effects.csv as written by tenknots.estimate.
SELECT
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

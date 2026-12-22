-- One local (Eastern) day of the season, with its length in hours and whether the rule was on.
WITH days AS (
  SELECT CAST(d AS DATE) AS local_date
  FROM range(DATE '{{ var("season_start") }}' - INTERVAL 1 DAY, DATE '{{ var("season_end") }}' + INTERVAL 2 DAY,
             INTERVAL 1 DAY) AS t(d)
), switch AS (
  -- all four ports share the same two switch times
  SELECT
    MIN(CAST(timezone('America/New_York', rule_on_at) AS DATE)) AS on_day,
    MIN(CAST(timezone('America/New_York', rule_off_at) AS DATE)) AS off_day
  FROM {{ ref('dim_zone') }}
)
SELECT
  local_date,
  CAST((epoch(CAST(local_date + INTERVAL 1 DAY AS TIMESTAMP) AT TIME ZONE 'America/New_York')
      - epoch(CAST(local_date AS TIMESTAMP) AT TIME ZONE 'America/New_York')) / 3600 AS INTEGER) AS hours_in_day,
  dayname(local_date) AS day_of_week,
  isodow(local_date) AS iso_day_of_week,
  local_date >= on_day AND local_date < off_day AS rule_on,
  strftime(local_date, '%Y-%m') AS month
FROM days CROSS JOIN switch

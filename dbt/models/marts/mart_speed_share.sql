-- One port, ship group and month: share of inside-band miles sailed over 10 knots, to set beside NOAA's
-- published figures (78% of Chesapeake miles under 10 knots in 2018-2019). This is the average of each
-- crossing's own share, so every crossing counts once. The README's figures weight by miles instead, and
-- the two differ when slow crossings log fewer moving miles.
SELECT
  zone_id,
  ship_group,
  strftime(local_date, '%Y-%m') AS month,
  BOOL_OR(rule_on) AS rule_on_any,
  BOOL_AND(rule_on) AS rule_on_all_month,
  COUNT(*) AS crossings,
  AVG(in_share_nm_over_10) AS share_miles_over_10_knots
FROM {{ ref('fct_zone_crossing') }}
WHERE in_share_nm_over_10 IS NOT NULL
GROUP BY ALL

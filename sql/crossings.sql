-- Turns ship positions into one row per zone crossing. Needs views: pings, dim_zone. Session time zone must be UTC.
-- 1. One position per ship per minute
CREATE OR REPLACE TEMP VIEW stg_pings AS
SELECT mmsi, ts, latitude AS lat, longitude AS lon, sog, length, vessel_type
FROM (
  SELECT *, DATE_TRUNC('MINUTE', base_date_time) AS ts,
    ROW_NUMBER() OVER (
      PARTITION BY mmsi, DATE_TRUNC('MINUTE', base_date_time)
      ORDER BY base_date_time, latitude, longitude) AS rn
  FROM pings
  WHERE sog IS NOT NULL AND sog < 60 AND length >= 20
)
WHERE rn >= 1;

-- 2. Distance from the entrance, and which side of the COLREGS line
CREATE OR REPLACE TEMP VIEW int_zone_pings AS
SELECT p.*, z.zone_id, z.on_utc, z.off_utc,
  2 * 3440.065 * ASIN(SQRT(
      POWER(SIN(RADIANS(p.lat - z.lat0) / 2), 2)
    + COS(RADIANS(z.lat0)) * COS(RADIANS(p.lat))
    * POWER(SIN(RADIANS(p.lon - z.lon0) / 2), 2))) AS nm,
  (z.lat_b - z.lat_a) * (p.lon - z.lon_a)
    - (z.lon_b - z.lon_a) * (p.lat - z.lat_a) > 0 AS is_seaward
FROM stg_pings p
JOIN dim_zone z
  ON p.lat BETWEEN z.lat0 - 1.5 AND z.lat0 + 1.5
 AND p.lon BETWEEN z.lon0 - 2 AND z.lon0 + 2;

-- 3. Remove single-ping spikes (impossible jump out and straight back)
CREATE OR REPLACE TEMP VIEW int_clean AS
WITH n AS (
  SELECT *,
    LAG(lat)  OVER w AS plat, LAG(lon)  OVER w AS plon, LAG(ts)  OVER w AS pts,
    LEAD(lat) OVER w AS nlat, LEAD(lon) OVER w AS nlon, LEAD(ts) OVER w AS nts
  FROM int_zone_pings
  WINDOW w AS (PARTITION BY zone_id, mmsi ORDER BY ts)
), d AS (
  SELECT *,
    60 * SQRT(POWER(lat - plat, 2) + POWER((lon - plon) * COS(RADIANS(lat)), 2)) AS d_in,
    60 * SQRT(POWER(nlat - lat, 2) + POWER((nlon - lon) * COS(RADIANS(lat)), 2)) AS d_out,
    60 * SQRT(POWER(nlat - plat, 2) + POWER((nlon - plon) * COS(RADIANS(lat)), 2)) AS d_skip,
    (UNIX_TIMESTAMP(ts) - UNIX_TIMESTAMP(pts)) / 3600.0 AS h_in,
    (UNIX_TIMESTAMP(nts) - UNIX_TIMESTAMP(ts)) / 3600.0 AS h_out
  FROM n
)
SELECT zone_id, mmsi, ts, lat, lon, sog, length, vessel_type, on_utc, off_utc, nm,
  is_seaward AND nm <= 35 AS in_corridor
FROM d
WHERE NOT COALESCE(d_in > 50 * h_in AND d_out > 50 * h_out
                   AND d_skip <= 50 * (h_in + h_out), FALSE);

-- 4. Compare each ping with the one before it
CREATE OR REPLACE TEMP VIEW int_steps AS
WITH prev AS (
  SELECT *,
    LAG(ts) OVER w AS prev_ts, LAG(lat) OVER w AS prev_lat, LAG(lon) OVER w AS prev_lon,
    LAG(sog) OVER w AS prev_sog, LAG(in_corridor) OVER w AS prev_in
  FROM int_clean
  WINDOW w AS (PARTITION BY zone_id, mmsi ORDER BY ts)
)
SELECT *,
  (UNIX_TIMESTAMP(ts) - UNIX_TIMESTAMP(prev_ts)) / 60.0 AS step_min,
  60 * SQRT(POWER(lat - prev_lat, 2)
          + POWER((lon - prev_lon) * COS(RADIANS(lat)), 2)) AS step_nm
FROM prev;

-- 5. Gaps and islands: a crossing is an unbroken stay in the corridor
CREATE OR REPLACE TEMP VIEW int_crossings AS
WITH flagged AS (
  SELECT *,
    CASE WHEN prev_ts IS NULL OR NOT prev_in OR step_min > 60 THEN 1 ELSE 0 END AS is_new
  FROM int_steps
  WHERE in_corridor
)
SELECT *,
  SUM(is_new) OVER (PARTITION BY zone_id, mmsi ORDER BY ts) AS crossing_no,
  CASE WHEN nm >= 5 AND nm < 18 THEN 'inside'
       WHEN nm >= 22 AND nm <= 35 THEN 'outside' END AS band,
  is_new = 0 AND sog < 1 AND prev_sog < 1 AS is_stopped
FROM flagged;

-- 6. One row per crossing
CREATE OR REPLACE TEMP VIEW fct_zone_crossing AS
WITH agg AS (
  SELECT zone_id, mmsi, crossing_no,
    MAX(vessel_type) AS vessel_type, MAX(length) AS length,
    MIN(ts) AS started_at, MAX(ts) AS ended_at,
    MIN_BY(nm, ts) > MAX_BY(nm, ts) AS is_inbound,
    MAX(on_utc) AS on_utc, MAX(off_utc) AS off_utc,
    SUM(CASE WHEN is_stopped THEN step_min ELSE 0 END) AS stopped_minutes,
    SUM(CASE WHEN band = 'inside'  AND is_new = 0 AND NOT is_stopped THEN step_nm END)  AS in_nm,
    SUM(CASE WHEN band = 'inside'  AND is_new = 0 AND NOT is_stopped THEN step_min END) AS in_min,
    SUM(CASE WHEN band = 'inside'  AND is_new = 0 AND NOT is_stopped THEN sog * step_nm END) AS in_sog_nm,
    SUM(CASE WHEN band = 'inside'  AND is_new = 0 AND NOT is_stopped AND sog > 10 THEN step_nm ELSE 0 END) AS in_nm_over_10,
    SUM(CASE WHEN band = 'outside' AND is_new = 0 AND NOT is_stopped THEN step_nm END)  AS out_nm,
    SUM(CASE WHEN band = 'outside' AND is_new = 0 AND NOT is_stopped THEN step_min END) AS out_min,
    SUM(CASE WHEN band = 'outside' AND is_new = 0 AND NOT is_stopped THEN sog * step_nm END) AS out_sog_nm
  FROM int_crossings
  GROUP BY zone_id, mmsi, crossing_no
), timed AS (
  SELECT *,
    TIMESTAMP_SECONDS((UNIX_TIMESTAMP(started_at) + UNIX_TIMESTAMP(ended_at)) DIV 2) AS mid_at
  FROM agg
  WHERE in_nm >= 8 AND out_nm >= 8
)
SELECT zone_id, mmsi, crossing_no, vessel_type, length, is_inbound,
  started_at, ended_at, stopped_minutes,
  TO_DATE(FROM_UTC_TIMESTAMP(mid_at, 'America/New_York')) AS local_date,
  mid_at >= on_utc AND mid_at < off_utc AS rule_on,
  (started_at < on_utc  + INTERVAL 6 HOURS AND ended_at > on_utc  - INTERVAL 6 HOURS) OR
  (started_at < off_utc + INTERVAL 6 HOURS AND ended_at > off_utc - INTERVAL 6 HOURS) AS near_switch,
  60 * in_nm / in_min   AS in_avg_speed_time,
  in_sog_nm / in_nm     AS in_avg_speed_dist,
  20 * in_min / in_nm   AS in_elapsed_minutes_per_20nm,
  in_nm_over_10 / in_nm AS in_share_nm_over_10,
  60 * out_nm / out_min AS out_avg_speed_time,
  out_sog_nm / out_nm   AS out_avg_speed_dist,
  20 * out_min / out_nm AS out_elapsed_minutes_per_20nm
FROM timed;

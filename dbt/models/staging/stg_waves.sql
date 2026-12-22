-- One UTC hour at buoy 44099, off the Chesapeake entrance.
SELECT
  CAST(hour_utc AS TIMESTAMP) AS hour_utc,
  CAST(timezone('America/New_York', CAST(hour_utc AS TIMESTAMP) AT TIME ZONE 'UTC') AS DATE) AS local_date,
  CAST(wave_height_m AS DOUBLE) AS wave_height_m,
  CAST(readings AS INTEGER) AS readings
FROM {{ source('ref', 'waves_hourly') }}

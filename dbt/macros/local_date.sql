{# The local day a crossing belongs to: its midpoint (whole seconds, rounded down) in Eastern time. #}
{% macro crossing_local_date(started_at, ended_at) -%}
CAST(timezone('America/New_York',
  make_timestamptz(CAST(floor((epoch({{ started_at }}) + epoch({{ ended_at }})) / 2) AS BIGINT) * 1000000)) AS DATE)
{%- endmacro %}

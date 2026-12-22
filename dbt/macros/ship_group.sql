{# Same groups as tenknots.crossings.SHIP_GROUP (AIS vessel type codes). #}
{% macro ship_group(code) -%}
CASE
  WHEN {{ code }} BETWEEN 70 AND 79 THEN 'cargo'
  WHEN {{ code }} BETWEEN 80 AND 89 THEN 'tanker'
  WHEN {{ code }} IN (31, 32, 52) THEN 'tug'
  WHEN {{ code }} = 30 THEN 'fishing'
  WHEN {{ code }} BETWEEN 60 AND 69 THEN 'passenger'
  WHEN {{ code }} IN (36, 37) THEN 'pleasure'
  WHEN {{ code }} IN (35, 55) THEN 'government'
  ELSE 'other' END
{%- endmacro %}

{#
  Small SQL helpers used across the models, so each BigQuery idiom is written once.
#}

{% macro to_int(expr) -%}
    cast({{ expr }} as int64)
{%- endmacro %}

{% macro to_float(expr) -%}
    cast({{ expr }} as float64)
{%- endmacro %}

{# 1 / 0 from a boolean, for counting and averaging flags #}
{% macro flag(expr) -%}
    case when {{ expr }} then 1 else 0 end
{%- endmacro %}

{% macro regex_contains(expr, pattern) -%}
    regexp_contains({{ expr }}, r'{{ pattern }}')
{%- endmacro %}

{# Median. BigQuery has no MEDIAN aggregate; APPROX_QUANTILES with 100 buckets is
   accurate to within 1% of rank (exact for the small-integer columns we use it on). #}
{% macro median(expr) -%}
    approx_quantiles({{ expr }}, 100)[offset(50)]
{%- endmacro %}

{# Integer series start..stop (inclusive) as a FROM item with one column `col`. #}
{% macro int_series(start, stop, alias, col) -%}
    unnest(generate_array({{ start }}, {{ stop }})) as {{ col }}
{%- endmacro %}

{% macro series_col(alias, col) -%}{{ col }}{%- endmacro %}

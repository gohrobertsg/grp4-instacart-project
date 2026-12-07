{#
  Layer names become BigQuery datasets as-is: raw, staging, core, marts, reference
  (instead of dbt's default <target>_<schema>). An optional prefix (env BQ_DATASET_PREFIX,
  e.g. "instacart_") keeps the datasets grouped inside a shared GCP project.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- set name = target.schema if custom_schema_name is none else custom_schema_name | trim -%}
    {{ env_var('BQ_DATASET_PREFIX', '') }}{{ name }}
{%- endmacro %}

{# The few places where DuckDB and Databricks need different SQL. #}

{% macro berlin_time(ts) %}{{ return(adapter.dispatch('berlin_time')(ts)) }}{% endmacro %}
{% macro default__berlin_time(ts) %}timezone('Europe/Berlin', timezone('UTC', {{ ts }})){% endmacro %}
{% macro spark__berlin_time(ts) %}from_utc_timestamp({{ ts }}, 'Europe/Berlin'){% endmacro %}

{% macro hours_between(first, last) %}{{ return(adapter.dispatch('hours_between')(first, last)) }}{% endmacro %}
{% macro default__hours_between(first, last) %}unnest(generate_series({{ first }}, {{ last }}, interval 1 hour)){% endmacro %}
{% macro spark__hours_between(first, last) %}explode(sequence({{ first }}, {{ last }}, interval 1 hour)){% endmacro %}

{% macro raw_observations() %}{{ return(adapter.dispatch('raw_observations')()) }}{% endmacro %}
{% macro default__raw_observations() %}read_parquet('{{ var("raw_files") }}'){% endmacro %}
{% macro spark__raw_observations() %}{{ var("raw_catalog") }}.{{ var("raw_schema") }}.observations{% endmacro %}

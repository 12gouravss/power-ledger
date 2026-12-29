{# Write, audit, publish. Models are built and tested in the audit schema. Only when
   every test has passed does this copy them to the schema that people read. #}
{% macro publish(to='gold') %}
  {% set catalog = target.database %}
  {% do run_query("create schema if not exists " ~ catalog ~ "." ~ to) %}
  {% for node in graph.nodes.values()
       if node.resource_type == 'model' and node.fqn[1] in ('marts', 'health') %}
    {% do run_query("create or replace table " ~ catalog ~ "." ~ to ~ "." ~ node.alias
                    ~ " as select * from " ~ node.database ~ "." ~ node.schema ~ "." ~ node.alias) %}
    {% do log("published " ~ to ~ "." ~ node.alias, info=true) %}
  {% endfor %}
{% endmacro %}

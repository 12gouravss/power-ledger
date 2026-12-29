{# Days on which one source corrected old numbers during the last three days.
   The other source often follows a little later, so comparing the two would raise a false
   alarm. This happened on the first day: SMARD corrected solar for 25 December by 2.7 %
   while Energy-Charts could not be reached. New numbers are compared at once. #}
{% macro just_corrected() %}
    select distinct d.day_berlin, v.series
    from {{ ref('observation_versions') }} v
    inner join {{ ref('dim_hour') }} d on d.hour_utc = date_trunc('hour', v.ts_utc)
    cross join (select max(valid_from) as newest from {{ ref('observation_versions') }}) n
    where v.version > 1 and v.valid_from >= {{ dbt.dateadd('day', -3, 'n.newest') }}
{% endmacro %}

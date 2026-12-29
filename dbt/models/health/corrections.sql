-- Numbers that changed after they were first seen, grouped by the run that noticed it.
select
    cast(valid_from as date) as noticed_on,
    source,
    series,
    cast(count(*) as int) as corrected_values,
    cast(sum(case when value is null then 1 else 0 end) as int) as withdrawn_values,
    sum(abs(changed_by)) as absolute_change,
    max(abs(changed_by)) as largest_change,
    min(ts_utc) as oldest_value,
    max(ts_utc) as newest_value
from {{ ref('observation_versions') }}
where version > 1
group by cast(valid_from as date), source, series

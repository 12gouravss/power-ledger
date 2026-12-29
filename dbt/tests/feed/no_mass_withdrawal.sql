-- Corrections are normal, even of whole months. A run that takes back more than 24 numbers
-- of one feed without a replacement is not: the source is probably broken.
with last_run as (
    select source, series, max(valid_from) as at_run
    from {{ ref('observation_versions') }}
    group by source, series
)
select v.source, v.series,
       sum(case when v.value is null then 1 else 0 end) as withdrawn
from {{ ref('observation_versions') }} v
inner join last_run r on v.source = r.source and v.series = r.series and v.valid_from = r.at_run
where v.version > 1
group by v.source, v.series
having sum(case when v.value is null then 1 else 0 end) > 24

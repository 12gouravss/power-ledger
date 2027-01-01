-- Compared with the newest day-ahead price, no feed may lag more than four days.
-- Two kinds of feeds get two weeks, with a warning before that:
-- SMARD sometimes publishes single technologies days later. Those hours stay empty in the
-- tables, so nothing wrong is shown (generation_arrives_with_demand gives the warning).
-- Energy-Charts is only there to check SMARD (second_source_keeps_up gives the warning).
-- This needs no clock, so it also works on old data.
select f.source, f.series, f.last_hour, p.newest
from {{ ref('feed_status') }} f
left join {{ ref('series') }} s on f.series = s.series
cross join (select max(last_hour) as newest from {{ ref('feed_status') }} where series = 'price') p
where {{ dbt.datediff('f.last_hour', 'p.newest', 'hour') }}
    > case when f.source = 'smard' and coalesce(s.kind, '') <> 'generation' then 96 else 336 end

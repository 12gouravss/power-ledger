-- Compared with the newest day-ahead price, no feed may lag more than four days.
-- The published tables are made from SMARD. Energy-Charts is only there to check it, so a long
-- outage there gives a warning first (second_source_keeps_up) and stops the build after two weeks.
-- This needs no clock, so it also works on old data.
select f.source, f.series, f.last_hour, p.newest
from {{ ref('feed_status') }} f
cross join (select max(last_hour) as newest from {{ ref('feed_status') }} where series = 'price') p
where {{ dbt.datediff('f.last_hour', 'p.newest', 'hour') }} > case when f.source = 'smard' then 96 else 336 end

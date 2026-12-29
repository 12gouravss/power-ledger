-- Compared with the newest day-ahead price, no feed may lag more than four days.
-- This needs no clock, so it also works on old data.
select f.source, f.series, f.last_hour, p.newest
from {{ ref('feed_status') }} f
cross join (select max(last_hour) as newest from {{ ref('feed_status') }} where series = 'price') p
where {{ dbt.datediff('f.last_hour', 'p.newest', 'hour') }} > 96

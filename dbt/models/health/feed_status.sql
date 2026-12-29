-- The state of each feed: how far it reaches, and how many numbers were held back.
select
    source,
    series,
    min(hour_utc) as first_hour,
    max(hour_utc) as last_hour,
    cast(count(*) as int) as hours,
    cast(sum(case when is_possible then 0 else 1 end) as int) as held_back
from {{ ref('hourly_values') }}
group by source, series

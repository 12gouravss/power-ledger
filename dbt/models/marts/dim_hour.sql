-- One row per real hour. In local time one day a year has 23 hours and one has 25,
-- so everything joins on hour_utc and only people read the local columns.
with span as (
    select min(hour_utc) as first_hour, max(hour_utc) as last_hour
    from {{ ref('hourly_values') }}
    where source = 'smard' and series = 'price'
),
hours as (
    select {{ hours_between('first_hour', 'last_hour') }} as hour_utc from span
),
local_hours as (
    select hour_utc, {{ berlin_time('hour_utc') }} as hour_berlin from hours
)
select
    cast(hour_utc as timestamp) as hour_utc,
    cast(hour_berlin as timestamp) as hour_berlin,
    cast(hour_berlin as date) as day_berlin,
    cast(extract(year from hour_berlin) as int) as year_berlin,
    cast(extract(month from hour_berlin) as int) as month_berlin,
    cast(extract(hour from hour_berlin) as int) as hour_of_day,
    cast(count(*) over (partition by cast(hour_berlin as date)) as int) as hours_in_day
from local_hours
where cast(hour_berlin as date) >= date '{{ var("first_day") }}'

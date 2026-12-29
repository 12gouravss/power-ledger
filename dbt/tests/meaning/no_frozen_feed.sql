-- A meter that repeats the same number for six hours is stuck. The longest real run is four.
with runs as (
    select source, series, value,
           row_number() over (partition by source, series order by hour_utc)
         - row_number() over (partition by source, series, value order by hour_utc) as run_no
    from {{ ref('hourly_values') }}
    where value > 100 and series <> 'other_renewable'
)
select source, series, value, count(*) as hours
from runs
group by source, series, value, run_no
having count(*) >= 6

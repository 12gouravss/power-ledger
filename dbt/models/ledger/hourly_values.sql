-- The newest version of each number, one row per hour. SMARD sends MWh per hour.
-- Energy-Charts sends average MW per 15 minutes, so the hour is the mean of four values.
-- An hour with fewer than four quarters is left out instead of guessed.
with newest as (
    select source, series, ts_utc, value
    from {{ ref('observation_versions') }}
    where valid_to is null and value is not null
),
hourly as (
    select source, series, ts_utc as hour_utc, value
    from newest
    where source = 'smard'
    union all
    select source, series, date_trunc('hour', ts_utc) as hour_utc, avg(value) as value
    from newest
    where source = 'energy_charts'
    group by source, series, date_trunc('hour', ts_utc)
    having count(*) = 4
)
select
    h.source,
    h.series,
    h.hour_utc,
    h.value,
    -- a number outside the possible range is kept here but never reaches the marts
    coalesce(h.value between s.lowest and s.highest, false) as is_possible
from hourly h
left join {{ ref('series') }} s on h.series = s.series

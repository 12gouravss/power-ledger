-- The same quantity from two public sources, side by side. Neither is called the truth.
with pairs as (
    select
        d.day_berlin,
        a.series,
        a.value as smard,
        b.value as charts,
        sum(a.value) over (partition by d.day_berlin, a.series) as smard_day,
        sum(b.value) over (partition by d.day_berlin, a.series) as charts_day
    from {{ ref('hourly_values') }} a
    inner join {{ ref('hourly_values') }} b
        on a.series = b.series and a.hour_utc = b.hour_utc and b.source = 'energy_charts'
    inner join {{ ref('dim_hour') }} d on a.hour_utc = d.hour_utc
    where a.source = 'smard'
)
select
    day_berlin,
    series,
    sum(smard) as smard_mwh,
    sum(charts) as energy_charts_mwh,
    sum(abs(smard - charts)) as absolute_gap_mwh,
    -- 0 when both days have the same shape, whatever their size; 1 when they share no hour
    sum(abs(smard / nullif(smard_day, 0) - charts / nullif(charts_day, 0))) / 2 as shape_gap,
    cast(count(*) as int) as hours_compared
from pairs
group by day_berlin, series

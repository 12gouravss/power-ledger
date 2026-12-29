-- Within one month the ratio between the two sources is constant. A day that leaves it
-- by more than 2 % was damaged in one of them. Solar varies a little more in winter.
select a.day_berlin, a.series, a.smard_mwh / a.energy_charts_mwh as ratio, f.middle
from {{ ref('source_agreement_day') }} a
inner join (
    select cast(date_trunc('month', day_berlin) as date) as month_berlin, series,
           median(smard_mwh / energy_charts_mwh) as middle
    from {{ ref('source_agreement_day') }}
    where hours_compared >= 23 and energy_charts_mwh > 1000
    group by cast(date_trunc('month', day_berlin) as date), series
) f on a.series = f.series and cast(date_trunc('month', a.day_berlin) as date) = f.month_berlin
where a.hours_compared >= 23 and a.energy_charts_mwh > 1000
  and abs(a.smard_mwh / a.energy_charts_mwh - f.middle) > 0.02 * f.middle

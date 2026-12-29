-- The two sources draw the same curve, but older months differ by one constant factor.
-- `factor` is that number, `spread` is how much single days move around it.
select
    cast(date_trunc('month', day_berlin) as date) as month_berlin,
    series,
    sum(smard_mwh) / sum(energy_charts_mwh) as factor,
    max(smard_mwh / energy_charts_mwh) - min(smard_mwh / energy_charts_mwh) as spread,
    cast(count(*) as int) as days_compared
from {{ ref('source_agreement_day') }}
where hours_compared >= 23 and energy_charts_mwh > 1000
group by cast(date_trunc('month', day_berlin) as date), series

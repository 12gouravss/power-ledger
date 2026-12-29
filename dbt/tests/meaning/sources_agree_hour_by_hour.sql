-- The shape of a day must match too. This catches a shifted hour, which leaves the daily
-- sum intact. The largest real difference since 2023 is 0.010 (solar).
select a.day_berlin, a.series, a.shape_gap
from {{ ref('source_agreement_day') }} a
left join ({{ just_corrected() }}) c on a.day_berlin = c.day_berlin and a.series = c.series
where c.series is null and smard_mwh > 5000 and hours_compared >= 23 and shape_gap > 0.03

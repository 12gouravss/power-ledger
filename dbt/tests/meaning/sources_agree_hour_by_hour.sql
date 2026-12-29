-- The shape of a day must match too. This catches a shifted hour, which leaves the daily
-- sum intact. The largest real difference since 2023 is 0.010 (solar).
select day_berlin, series, shape_gap
from {{ ref('source_agreement_day') }}
where smard_mwh > 5000 and hours_compared >= 23 and shape_gap > 0.03

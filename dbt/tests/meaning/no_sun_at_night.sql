-- Catches shifted clocks. The real maximum at these hours since 2023 is 116 MWh.
select hour_utc, hour_of_day, solar_mwh
from {{ ref('fct_market_hour') }}
where hour_of_day in (23, 0, 1, 2) and solar_mwh > 250

-- Germany trades with its neighbours, so generation never equals demand, but it stays near.
-- Real days since 2023 lie between 0.74 and 1.37.
select day_berlin, sum(generation_mwh) / sum(load_mwh) as ratio
from {{ ref('fct_market_hour') }}
where generation_mwh is not null and load_mwh is not null
group by day_berlin
having count(*) >= 23 and sum(generation_mwh) / sum(load_mwh) not between 0.65 and 1.5

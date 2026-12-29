-- What does one MWh cost if a flexible machine runs four hours in a row?
-- Day-ahead prices are public around 1 pm the day before, so "cheapest" is a plan
-- anyone could have made in time, not hindsight.
with blocks as (
    select
        day_berlin,
        hour_of_day,
        price_eur_mwh,
        avg(price_eur_mwh) over four_hours as block_price,
        count(price_eur_mwh) over four_hours as hours_in_block
    from {{ ref('fct_market_hour') }}
    window four_hours as (partition by day_berlin order by hour_utc rows between current row and 3 following)
)
select
    day_berlin,
    avg(price_eur_mwh) as any_time,
    -- On the day the clocks go forward there is no hour 2, so that night starts at 3.
    coalesce(
        min(case when hour_of_day = 2 and hours_in_block = 4 then block_price end),
        min(case when hour_of_day = 3 and hours_in_block = 4 then block_price end)
    ) as night,
    min(case when hour_of_day = 11 and hours_in_block = 4 then block_price end) as midday,
    min(case when hour_of_day = 17 and hours_in_block = 4 then block_price end) as evening,
    min(case when hours_in_block = 4 then block_price end) as cheapest
from blocks
group by day_berlin
having count(price_eur_mwh) = count(*) and count(*) >= 23

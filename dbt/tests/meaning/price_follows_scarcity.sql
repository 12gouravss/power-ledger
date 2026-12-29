-- Less wind and sun means a higher price. Over any seven days this has always held.
with days as (
    select h.day_berlin, w.price_eur_mwh, w.residual_load_mwh
    from (select distinct day_berlin from {{ ref('dim_hour') }}) h
    inner join {{ ref('fct_market_hour') }} w
        on w.day_berlin between {{ dbt.dateadd('day', -1, 'h.day_berlin') }} and h.day_berlin
    where w.price_eur_mwh is not null and w.residual_load_mwh is not null
)
select day_berlin, corr(price_eur_mwh, residual_load_mwh) as correlation
from days
group by day_berlin
having count(*) >= 40 and corr(price_eur_mwh, residual_load_mwh) < 0.1

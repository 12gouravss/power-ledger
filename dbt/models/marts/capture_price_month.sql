{%- set techs = ['solar','wind_onshore','wind_offshore','biomass','lignite','hard_coal','gas'] -%}
-- What each technology really earned per MWh. Solar sells when the sun shines everywhere,
-- so it gets less than the average price.
{% for t in techs %}
select
    cast(date_trunc('month', day_berlin) as date) as month_berlin,
    '{{ t }}' as series,
    sum({{ t }}_mwh) as sold_mwh,
    sum(price_eur_mwh * {{ t }}_mwh) as value_eur,
    avg(price_eur_mwh) as average_price,
    sum(price_eur_mwh * {{ t }}_mwh) / nullif(sum({{ t }}_mwh), 0) as capture_price,
    coalesce(sum(case when price_eur_mwh < 0 then {{ t }}_mwh end), 0) as sold_below_zero_mwh
from {{ ref('fct_market_hour') }}
where {{ t }}_mwh is not null and price_eur_mwh is not null
group by cast(date_trunc('month', day_berlin) as date)
{% if not loop.last %}union all{% endif %}
{% endfor %}

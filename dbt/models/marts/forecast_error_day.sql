{%- set techs = ['solar','wind_onshore','wind_offshore'] -%}
-- How far the day-ahead forecast was from what happened. Only complete days count.
{% for t in techs %}
select
    day_berlin,
    '{{ t }}' as series,
    sum({{ t }}_mwh) as actual_mwh,
    sum({{ t }}_forecast_mwh) as forecast_mwh,
    sum(abs({{ t }}_forecast_mwh - {{ t }}_mwh)) as absolute_error_mwh
from {{ ref('fct_market_hour') }}
group by day_berlin
having count({{ t }}_mwh) = count(*) and count({{ t }}_forecast_mwh) = count(*) and count(*) >= 23
{% if not loop.last %}union all{% endif %}
{% endfor %}

{%- set generation = ['solar','wind_onshore','wind_offshore','biomass','hydro','other_renewable',
                      'lignite','hard_coal','gas','pumped_storage','other_conventional'] -%}
{%- set renewable = generation[:6] -%}
{%- set other = ['price','load','solar_forecast','wind_onshore_forecast','wind_offshore_forecast'] -%}
-- One row per hour with price, demand, generation and the forecasts.
with wide as (
    select
        hour_utc
        {%- for s in other + generation %},
        max(case when series = '{{ s }}' then value end) as {{ s }}
        {%- endfor %}
    from {{ ref('hourly_values') }}
    where source = 'smard' and is_possible
    group by hour_utc
)
select
    d.hour_utc,
    d.day_berlin,
    d.hour_of_day,
    w.price as price_eur_mwh,
    w.load as load_mwh,
    {% for s in generation %}w.{{ s }} as {{ s }}_mwh,
    {% endfor -%}
    {% for s in other[2:] %}w.{{ s }} as {{ s }}_mwh,
    {% endfor -%}
    {{ 'w.' ~ generation | join(' + w.') }} as generation_mwh,
    {{ 'w.' ~ renewable | join(' + w.') }} as renewable_mwh,
    w.load - w.solar - w.wind_onshore - w.wind_offshore as residual_load_mwh
from {{ ref('dim_hour') }} d
left join wide w on d.hour_utc = w.hour_utc

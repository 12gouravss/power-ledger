-- SMARD normally publishes demand and generation together. A series that ends more than 36
-- hours before demand is missing. On 27 December 2026 this happened to wind and solar for
-- days, while prices and demand went on. So this is a warning, and feeds_keep_up stops the
-- build after two weeks.
{{ config(severity='warn') }}
select f.series, f.last_hour, l.last_hour as demand_last_hour
from {{ ref('feed_status') }} f
inner join {{ ref('series') }} s on f.series = s.series and s.kind = 'generation'
cross join (select last_hour from {{ ref('feed_status') }} where source = 'smard' and series = 'load') l
where f.source = 'smard' and {{ dbt.datediff('f.last_hour', 'l.last_hour', 'hour') }} > 36

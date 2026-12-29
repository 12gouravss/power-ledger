-- SMARD publishes demand and generation together. A series that ends more than 36 hours
-- before demand was left out of the last delivery.
select f.series, f.last_hour, l.last_hour as demand_last_hour
from {{ ref('feed_status') }} f
inner join {{ ref('series') }} s on f.series = s.series and s.kind = 'generation'
cross join (select last_hour from {{ ref('feed_status') }} where source = 'smard' and series = 'load') l
where f.source = 'smard' and {{ dbt.datediff('f.last_hour', 'l.last_hour', 'hour') }} > 36

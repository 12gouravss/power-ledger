-- While the second source is late, nobody checks the newest SMARD days. Say so in the log.
{{ config(severity='warn') }}
select f.source, f.series, f.last_hour, p.newest
from {{ ref('feed_status') }} f
cross join (select max(last_hour) as newest from {{ ref('feed_status') }} where series = 'price') p
where f.source <> 'smard' and {{ dbt.datediff('f.last_hour', 'p.newest', 'hour') }} > 96

-- A series that vanishes leaves no bad row behind, so its absence needs its own test.
select s.series
from {{ ref('series') }} s
left join {{ ref('feed_status') }} f on s.series = f.series and f.source = 'smard'
where f.series is null

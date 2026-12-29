-- Every version of every number, exactly as it arrived. `as_of` hides what came later.
select
    cast(source as string)    as source,
    cast(series as string)    as series,
    cast(ts_utc as timestamp) as ts_utc,
    cast(value as double)     as value,
    cast(seen_at as timestamp) as seen_at,
    cast(run_id as string)    as run_id
from {{ raw_observations() }}
where cast(seen_at as timestamp) <= timestamp '{{ var("as_of") }}'

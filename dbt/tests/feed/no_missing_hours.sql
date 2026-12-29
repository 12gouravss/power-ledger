-- Between its first and last hour a feed has every hour.
select * from (
    select source, series, first_hour, last_hour, hours,
           {{ dbt.datediff('first_hour', 'last_hour', 'hour') }} + 1 as expected
    from {{ ref('feed_status') }}
) t where hours <> expected

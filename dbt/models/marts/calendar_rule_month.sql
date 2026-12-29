-- Can a plain timer be good enough? For each calendar month the cheaper of "night" and
-- "midday" is picked from 2023 and 2024 only, then judged on the years after them.
with months as (
    select
        cast(extract(year from day_berlin) as int) as year_berlin,
        cast(extract(month from day_berlin) as int) as month_of_year,
        cast(count(*) as int) as days,
        avg(any_time) as any_time,
        avg(night) as night,
        avg(midday) as midday,
        avg(cheapest) as cheapest
    from {{ ref('flexible_load_day') }}
    group by cast(extract(year from day_berlin) as int), cast(extract(month from day_berlin) as int)
),
learned as (
    select month_of_year, case when avg(midday) < avg(night) then 'midday' else 'night' end as rule
    from months
    where year_berlin in (2023, 2024)
    group by month_of_year
)
select
    m.*,
    l.rule,
    case when l.rule = 'midday' then m.midday else m.night end as calendar_rule
from months m
inner join learned l on m.month_of_year = l.month_of_year
where m.year_berlin > 2024

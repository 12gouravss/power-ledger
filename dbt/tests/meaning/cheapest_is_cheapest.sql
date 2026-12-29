-- A rule can never beat the best plan, and the best plan can never lose to the average.
select * from {{ ref('flexible_load_day') }}
where cheapest > least(night, midday, evening, any_time) + 0.0001
   or night is null or midday is null or evening is null

-- Impossible values are already held back from the marts. This makes sure somebody looks.
select * from {{ ref('hourly_values') }} where not is_possible

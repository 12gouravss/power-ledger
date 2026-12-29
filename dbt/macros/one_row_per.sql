{% test one_row_per(model, columns, where=none) %}
select {{ columns | join(', ') }}, count(*) as copies
from {{ model }}
{% if where %}where {{ where }}{% endif %}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}

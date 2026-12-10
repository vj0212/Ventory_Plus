-- Each ingredient has at most one decision-support row per hour in this store.
select event_hour, ingredient_id
from {{ ref('fct_inventory_depletion') }}
group by event_hour, ingredient_id
having count(*) <> 1

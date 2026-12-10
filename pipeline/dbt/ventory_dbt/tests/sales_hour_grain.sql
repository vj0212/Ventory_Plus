select event_hour, item_id
from {{ ref('fct_hourly_sales_velocity') }}
group by event_hour, item_id
having count(*) <> 1

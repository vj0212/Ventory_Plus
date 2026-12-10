-- Mart quantities are independently rounded to four decimals.
select event_hour, ingredient_id
from {{ ref('fct_inventory_depletion') }}
where abs(measured_usage - theoretical_usage - variance_qty) > 0.0002
   or closing_on_hand < 0
   or readings < 0

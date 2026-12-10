{{ config(materialized='view') }}

select
    window_start,
    window_end,
    date_trunc('hour', window_start) as event_hour,
    ingredient_id,
    device_id,
    cast(pos_expected_qty as double) as pos_expected_qty,
    cast(iot_measured_qty as double) as iot_measured_qty,
    cast(residual_qty as double) as residual_qty,
    cast(on_hand_qty as double) as on_hand_qty,
    cast(temperature_c as double) as temperature_c,
    readings
from {{ source('silver', 'merged_inventory_events') }}
where ingredient_id is not null

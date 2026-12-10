{{ config(materialized='view') }}

with src as (
    select * from {{ source('bronze', 'iot_scale_readings') }}
),

ranked as (
    select
        *,
        row_number() over (partition by device_id, event_ts order by ingested_at desc) as rn
    from src
)

select
    device_id,
    store_id,
    ingredient_id,
    storage_unit,
    cast(weight_kg as double) as weight_kg,
    cast(temperature_c as double) as temperature_c,
    cast(battery_pct as double) as battery_pct,
    event_ts,
    date_trunc('hour', event_ts) as event_hour
from ranked
where rn = 1
  and device_id is not null
  and weight_kg between 0 and 500
  and temperature_c between -30 and 60

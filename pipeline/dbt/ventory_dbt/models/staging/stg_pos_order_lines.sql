{{ config(materialized='view') }}

with src as (
    select * from {{ source('bronze', 'pos_order_lines') }}
),

ranked as (
    select
        *,
        row_number() over (partition by line_id order by ingested_at desc) as rn
    from src
)

select
    line_id,
    transaction_id,
    store_id,
    channel,
    payment_method,
    item_id,
    cast(qty as integer) as qty,
    cast(unit_price as double) as unit_price,
    cast(coalesce(discount_pct, 0) as double) as discount_pct,
    cast(net_amount as double) as net_amount,
    event_ts,
    date_trunc('hour', event_ts) as event_hour
from ranked
where rn = 1
  and item_id is not null
  and qty > 0
  and net_amount >= 0

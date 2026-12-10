{{ config(materialized='table') }}

with hourly as (
    select
        l.event_hour,
        l.item_id,
        count(distinct l.transaction_id) as orders,
        sum(l.qty) as units_sold,
        sum(l.net_amount) as net_revenue,
        sum(l.unit_price * l.qty - l.net_amount) as discount_amount
    from {{ ref('stg_pos_order_lines') }} l
    group by l.event_hour, l.item_id
)

select
    h.event_hour,
    h.item_id,
    e.item_name,
    e.category,
    h.orders,
    h.units_sold,
    round(h.net_revenue, 2) as net_revenue,
    round(h.discount_amount, 2) as discount_amount,
    round(h.units_sold * e.contribution_margin - h.discount_amount, 2) as contribution,
    avg(h.units_sold) over (
        partition by h.item_id order by h.event_hour range between interval '2' hour preceding and current row
    ) as units_rolling_3h
from hourly h
left join {{ ref('dim_menu_economics') }} e on h.item_id = e.item_id

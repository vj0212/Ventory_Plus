{{ config(materialized='table') }}

with bom as (
    select
        r.item_id,
        sum(r.qty_per_portion * i.unit_cost) as theoretical_cogs,
        count(*) as ingredient_count
    from {{ ref('recipes') }} r
    join {{ ref('ingredients') }} i on r.ingredient_id = i.ingredient_id
    group by r.item_id
)

select
    m.item_id,
    m.item_name,
    m.category,
    cast(m.price as double) as price,
    round(b.theoretical_cogs, 4) as theoretical_cogs,
    round(m.price - b.theoretical_cogs, 4) as contribution_margin,
    round((m.price - b.theoretical_cogs) / m.price, 4) as margin_pct,
    b.ingredient_count
from {{ ref('menu_items') }} m
join bom b on m.item_id = b.item_id

{{ config(materialized='table') }}

with hourly as (
    select
        event_hour,
        ingredient_id,
        sum(pos_expected_qty) as theoretical_usage,
        sum(iot_measured_qty) as measured_usage,
        sum(residual_qty) as variance_qty,
        max_by(on_hand_qty, window_end) filter (where on_hand_qty is not null) as closing_on_hand,
        avg(temperature_c) as avg_temperature_c,
        max(temperature_c) as max_temperature_c,
        sum(readings) as readings
    from {{ ref('stg_merged_inventory_events') }}
    group by event_hour, ingredient_id
),

rolled as (
    select
        h.*,
        avg(h.measured_usage) over (
            partition by h.ingredient_id order by h.event_hour range between interval '2' hour preceding and current row
        ) as depletion_rate_3h
    from hourly h
)

select
    r.event_hour,
    r.ingredient_id,
    i.ingredient_name,
    i.unit,
    round(r.theoretical_usage, 4) as theoretical_usage,
    round(r.measured_usage, 4) as measured_usage,
    round(r.variance_qty, 4) as variance_qty,
    round(r.variance_qty * i.unit_cost, 2) as variance_value,
    round(r.closing_on_hand, 3) as closing_on_hand,
    round(r.depletion_rate_3h, 4) as depletion_rate_per_hour,
    case when r.depletion_rate_3h > 0 then round(r.closing_on_hand / r.depletion_rate_3h, 2) end as hours_of_cover,
    round(r.avg_temperature_c, 2) as avg_temperature_c,
    round(r.max_temperature_c, 2) as max_temperature_c,
    r.readings
from rolled r
left join {{ ref('ingredients') }} i on r.ingredient_id = i.ingredient_id

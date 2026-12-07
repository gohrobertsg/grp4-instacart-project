-- When do customers shop? Orders by day-of-week x hour (heatmap-ready).
select
    t.time_slot_key,
    t.day_name,
    t.order_dow,
    t.order_hour_of_day,
    t.day_part,
    t.is_weekend,
    count(o.order_id)                     as orders,
    round(avg(o.basket_size), 2)          as avg_basket_size,
    round(avg(o.reorder_rate), 3)         as avg_reorder_rate
from {{ ref('dim_time_slot') }} t
left join {{ ref('fct_orders') }} o using (time_slot_key)
group by 1, 2, 3, 4, 5, 6

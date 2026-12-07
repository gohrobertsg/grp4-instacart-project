{#- Cluster by customer and time slot, the usual filters on order-level questions. -#}
{{ config(cluster_by=['user_id', 'time_slot_key']) }}
-- FACT: one row per order (header grain).
-- Derived measures: basket size, reorders, estimated value, and the customer's
-- running timeline + running spend ("how much a customer has spent over time").
with items as (
    select
        op.order_id,
        count(*)                                        as basket_size,
        sum({{ flag('op.is_reordered') }})              as reordered_items,
        sum(coalesce(p.est_unit_price_usd, 0))          as est_order_value_usd
    from {{ ref('stg_order_products') }} op
    left join {{ ref('dim_product') }} p using (product_id)
    group by 1
),
o as (
    select
        o.*,
        -- days since the customer's first order (Instacart has no real dates)
        sum(coalesce(o.days_since_prior_order, 0)) over (
            partition by o.user_id order by o.order_number
            rows between unbounded preceding and current row)  as customer_day
    from {{ ref('stg_orders') }} o
)
select
    o.order_id,
    o.user_id,
    o.time_slot_key,
    o.eval_set,
    o.order_number,
    o.days_since_prior_order,
    o.is_first_order,
    o.is_gap_capped,
    o.eval_set in ('train', 'test')                         as is_latest_order,
    {{ to_int('o.customer_day') }}                          as customer_day,
    {{ to_int('floor(o.customer_day / 30) + 1') }}          as tenure_month,
    i.order_id is not null                                  as has_line_items,  -- false for 'test' orders
    i.basket_size,
    i.reordered_items,
    i.basket_size - i.reordered_items                       as new_items,
    round(i.reordered_items / i.basket_size, 4)             as reorder_rate,
    round(i.est_order_value_usd, 2)                         as est_order_value_usd,
    sum(coalesce(i.basket_size, 0)) over w                  as cumulative_items,
    round(sum(coalesce(i.est_order_value_usd, 0)) over w, 2) as cumulative_est_spend_usd
from o
left join items i using (order_id)
window w as (partition by o.user_id order by o.order_number
             rows between unbounded preceding and current row)

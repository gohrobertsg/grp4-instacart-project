{#- Partition by tenure month (integer range) and cluster by the two most-filtered keys,
    so product and customer queries scan only the blocks they need. -#}
{{ config(
    partition_by={'field': 'tenure_month', 'data_type': 'int64',
                  'range': {'start': 1, 'end': 25, 'interval': 1}},
    cluster_by=['product_id', 'user_id']
) }}
-- FACT: one row per product line in an order (finest grain, ~33.8M rows).
-- Carries the foreign keys of every dimension so analysts can slice by
-- product, customer and time slot with single-hop joins.
select
    op.order_id,
    op.product_id,
    o.user_id,
    o.time_slot_key,
    o.eval_set,
    o.order_number,
    o.tenure_month,
    op.add_to_cart_order,
    op.is_reordered,
    1                                 as quantity,       -- dataset records presence, not quantity
    p.est_unit_price_usd              as est_line_value_usd
from {{ ref('stg_order_products') }} op
join {{ ref('fct_orders') }} o  using (order_id)
left join {{ ref('dim_product') }} p using (product_id)

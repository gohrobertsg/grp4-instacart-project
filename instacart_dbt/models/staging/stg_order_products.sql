-- One row per product line in an order. Prior + train lines are the same
-- grain, so we union them and keep the origin for lineage.
with unioned as (
    select order_id, product_id, add_to_cart_order, reordered, 'prior' as source_set
    from {{ source('raw', 'order_products_prior') }}
    union all
    select order_id, product_id, add_to_cart_order, reordered, 'train' as source_set
    from {{ source('raw', 'order_products_train') }}
)
select
    order_id,
    product_id,
    add_to_cart_order,
    reordered = 1      as is_reordered,
    source_set
from unioned
where order_id is not null
  and product_id is not null
-- defensive de-duplication: a product should appear once per order
qualify row_number() over (partition by order_id, product_id order by add_to_cart_order) = 1

-- Logic check: nothing can be a "reorder" on a customer's very first order.
select order_id, product_id
from {{ ref('fct_order_items') }}
where order_number = 1 and is_reordered

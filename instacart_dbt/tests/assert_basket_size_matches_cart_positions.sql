-- Logic check: add_to_cart_order should run 1..N with no gaps, so max position = line count.
select order_id, count(*) as lines, max(add_to_cart_order) as max_pos, min(add_to_cart_order) as min_pos
from {{ ref('fct_order_items') }}
group by 1
having max(add_to_cart_order) <> count(*) or min(add_to_cart_order) <> 1

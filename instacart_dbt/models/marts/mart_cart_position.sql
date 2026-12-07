-- Reorder rate by add-to-cart position (positions above 25 grouped as 25).
select
    least(add_to_cart_order, 25) as add_to_cart_position,
    count(*)                     as items,
    round(avg({{ flag('is_reordered') }}), 4) as reorder_rate
from {{ ref('fct_order_items') }}
group by 1

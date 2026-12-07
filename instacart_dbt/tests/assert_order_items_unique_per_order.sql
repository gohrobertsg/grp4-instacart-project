-- Duplicate check: a product must appear at most once in an order.
select order_id, product_id, count(*) as n
from {{ ref('fct_order_items') }}
group by 1, 2
having count(*) > 1

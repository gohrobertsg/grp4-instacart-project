-- What each segment buys: share of the segment's items by department.
with x as (
    select c.customer_segment, p.department, count(*) as items
    from {{ ref('fct_order_items') }} f
    join {{ ref('dim_customer') }} c using (user_id)
    join {{ ref('dim_product') }}  p using (product_id)
    group by 1, 2
)
select customer_segment, department, items,
       round(items / sum(items) over (partition by customer_segment), 4) as share_of_segment_items
from x

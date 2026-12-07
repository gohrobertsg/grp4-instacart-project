select
    p.department,
    count(*)                                         as units_sold,
    count(distinct f.order_id)                       as orders_containing,
    count(distinct f.product_id)                     as active_products,
    round(avg({{ flag('f.is_reordered') }}), 3)      as reorder_rate,
    round(sum(f.est_line_value_usd), 0)              as est_sales_value_usd,
    round(100.0 * count(*) / sum(count(*)) over (), 2) as pct_of_units
from {{ ref('fct_order_items') }} f
join {{ ref('dim_product') }} p using (product_id)
group by 1

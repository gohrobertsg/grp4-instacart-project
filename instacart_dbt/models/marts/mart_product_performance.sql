-- Product league table: volume, reach, loyalty (reorder) and basket position.
with f as (
    select
        product_id,
        count(*)                                   as units_sold,
        count(distinct user_id)                    as unique_customers,
        avg({{ flag('is_reordered') }})            as reorder_rate,
        avg(add_to_cart_order)                     as avg_cart_position,
        sum(est_line_value_usd)                    as est_sales_value_usd
    from {{ ref('fct_order_items') }}
    group by 1
)
select
    p.product_id,
    p.product_name,
    p.aisle,
    p.department,
    p.is_organic,
    f.units_sold,
    f.unique_customers,
    round(f.reorder_rate, 3)                       as reorder_rate,
    round(f.avg_cart_position, 2)                  as avg_cart_position,
    round(f.est_sales_value_usd, 0)                as est_sales_value_usd,
    round(f.units_sold / sum(f.units_sold) over (), 6) as share_of_units,
    rank() over (order by f.units_sold desc)       as units_rank
from f
join {{ ref('dim_product') }} p using (product_id)

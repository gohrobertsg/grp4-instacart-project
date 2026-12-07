-- Monthly trend. Instacart has no calendar dates, so "month" = customer tenure
-- month (30-day buckets from each customer's first order, rebuilt from the
-- cumulative days_since_prior_order). It answers: how does order activity evolve
-- as customers mature?
select
    o.tenure_month,
    count(distinct o.user_id)                                   as active_customers,
    count(*)                                                    as orders,
    sum(o.basket_size)                                          as items_sold,
    round(sum(o.est_order_value_usd), 0)                        as est_sales_value_usd,
    round(count(*) / count(distinct o.user_id), 2)              as orders_per_active_customer,
    round(avg(o.basket_size), 2)                                as avg_basket_size,
    round(sum(o.reordered_items) / sum(o.basket_size), 3)       as reorder_rate
from {{ ref('fct_orders') }} o
where o.has_line_items
group by 1
order by 1

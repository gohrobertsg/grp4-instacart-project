-- Segment scorecard: size, behaviour and share of volume per behavioural segment.
select
    customer_segment,
    count(*)                                                     as customers,
    round(100.0 * count(*) / sum(count(*)) over (), 1)           as pct_customers,
    round(avg(total_orders), 1)                                  as avg_orders,
    round(avg(avg_days_between_orders), 1)                       as avg_days_between_orders,
    round(avg(avg_basket_size), 1)                               as avg_basket_size,
    round(avg(reorder_rate), 3)                                  as avg_reorder_rate,
    sum(total_items)                                             as total_items,
    round(100.0 * sum(total_items) / sum(sum(total_items)) over (), 1) as pct_of_items,
    round(avg(est_lifetime_value_usd), 0)                        as avg_est_lifetime_value_usd
from {{ ref('dim_customer') }}
group by 1
order by 1

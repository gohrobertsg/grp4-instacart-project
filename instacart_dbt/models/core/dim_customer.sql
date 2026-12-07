-- DIMENSION: customer, with lifetime behaviour attributes and a behavioural segment.
-- (Instacart is anonymised - user_id is the only identity attribute available.)
with o as (select * from {{ ref('fct_orders') }}),
agg as (
    select
        user_id,
        count(*)                                                as total_orders,
        max(customer_day)                                       as lifetime_days,
        round(avg(days_since_prior_order), 1)                   as avg_days_between_orders,
        max(case when is_latest_order then days_since_prior_order end) as recency_days,
        sum(basket_size)                                        as total_items,
        round(avg(basket_size), 1)                              as avg_basket_size,
        round(sum(reordered_items) / nullif(sum(basket_size) - sum(case when is_first_order then basket_size else 0 end), 0), 3)
                                                                as reorder_rate,
        round(sum(est_order_value_usd), 2)                      as est_lifetime_value_usd,
        max(case when is_latest_order then eval_set end)        as latest_order_set
    from o
    group by 1
)
select
    *,
    case
        when total_orders >= 30 and avg_days_between_orders <= 10  then '1. Power Weekly Shoppers'
        when total_orders >= 10 and avg_days_between_orders <= 15  then '2. Loyal Regulars'
        when avg_days_between_orders >= 20 and total_orders < 10   then '4. Lapsing / Monthly'
        when total_orders < 10                                     then '5. New / Trial'
        else                                                            '3. Occasional Stock-up'
    end as customer_segment
from agg

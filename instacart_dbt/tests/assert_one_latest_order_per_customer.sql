-- Logic check: every customer has exactly one 'latest' (train or test) order, and it is their last.
with x as (
    select user_id,
           sum({{ flag('is_latest_order') }}) as latest_orders,
           max(order_number)         as max_order,
           max(case when is_latest_order then order_number end) as latest_order_number
    from {{ ref('fct_orders') }}
    group by 1
)
select * from x where latest_orders <> 1 or latest_order_number <> max_order

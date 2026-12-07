-- One-row table of headline KPIs for the dashboard / deck.
select
    (select count(*) from {{ ref('dim_customer') }})                                   as customers,
    (select count(*) from {{ ref('fct_orders') }})                                     as orders,
    (select count(*) from {{ ref('fct_order_items') }})                                as items_sold,
    (select count(*) from {{ ref('dim_product') }})                                    as products,
    (select round(avg(basket_size), 2) from {{ ref('fct_orders') }} where has_line_items) as avg_basket_size,
    (select round(avg({{ flag('is_reordered') }}), 4) from {{ ref('fct_order_items') }}) as reorder_rate,
    (select {{ median('days_since_prior_order') }} from {{ ref('fct_orders') }})    as median_days_between_orders,
    (select round(avg(total_orders), 2) from {{ ref('dim_customer') }})                as avg_orders_per_customer

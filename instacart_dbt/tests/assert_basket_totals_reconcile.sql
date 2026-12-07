-- Consistency check: order-level basket_size totals equal the line-level fact.
select *
from (select sum(basket_size) as header_items from {{ ref('fct_orders') }}) h,
     (select count(*)          as line_items   from {{ ref('fct_order_items') }}) l
where h.header_items <> l.line_items

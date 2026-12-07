-- Logic check: days_since_prior_order is NULL exactly when it is the customer's first order.
select order_id, order_number, days_since_prior_order
from {{ ref('fct_orders') }}
where (order_number = 1) <> (days_since_prior_order is null)

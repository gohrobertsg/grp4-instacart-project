-- Logic check: gap between orders must be within Instacart's documented 0-30 day range.
select order_id, days_since_prior_order
from {{ ref('fct_orders') }}
where days_since_prior_order < 0 or days_since_prior_order > 30

-- Logic check: Kaggle 'test' orders have no products by design; anything else must have lines.
select order_id, eval_set, has_line_items
from {{ ref('fct_orders') }}
where (eval_set = 'test') = has_line_items

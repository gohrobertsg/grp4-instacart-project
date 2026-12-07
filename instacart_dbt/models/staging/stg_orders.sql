-- One row per order. Light cleaning + typed, named columns.
select
    order_id,
    user_id,
    lower(trim(eval_set))                       as eval_set,
    order_number,
    order_dow,
    order_hour_of_day,
    -- first order has no prior order -> NULL is correct, keep it but flag it
    days_since_prior_order,
    order_number = 1                            as is_first_order,
    -- Instacart caps the gap at 30 days, so 30 means "30 or more"
    coalesce(days_since_prior_order = 30, false) as is_gap_capped,
    order_dow * 24 + order_hour_of_day          as time_slot_key
from {{ source('raw', 'orders') }}
where order_id is not null
  and user_id  is not null

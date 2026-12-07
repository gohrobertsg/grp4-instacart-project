-- Customer spend over time: median running est. spend at the end of each tenure month, per segment.
with last_in_month as (
    select user_id, tenure_month, max(cumulative_est_spend_usd) as cum_spend, max(cumulative_items) as cum_items
    from {{ ref('fct_orders') }}
    where tenure_month <= 12
    group by 1, 2
)
select
    c.customer_segment,
    l.tenure_month,
    count(*)                  as customers,
    {{ median('l.cum_spend') }} as median_cum_est_spend_usd,
    {{ median('l.cum_items') }} as median_cum_items
from last_in_month l
join {{ ref('dim_customer') }} c using (user_id)
group by 1, 2
having count(*) >= 500

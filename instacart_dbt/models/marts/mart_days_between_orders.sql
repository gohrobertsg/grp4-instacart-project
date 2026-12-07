-- Distribution of days between consecutive orders (30 = "30 or more", Instacart caps the gap).
select
    {{ to_int('days_since_prior_order') }} as days_since_prior_order,
    count(*)                        as orders,
    round(count(*) / sum(count(*)) over (), 4) as share_of_orders
from {{ ref('fct_orders') }}
where days_since_prior_order is not null
group by 1

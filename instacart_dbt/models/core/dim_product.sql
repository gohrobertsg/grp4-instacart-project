-- DIMENSION: product (denormalised with aisle & department -> classic star, no snowflake joins)
select
    p.product_id,
    p.product_name,
    p.aisle_id,
    p.aisle,
    p.department_id,
    p.department,
    p.is_organic,
    p.is_uncategorised,
    pr.est_avg_unit_price_usd as est_unit_price_usd
from {{ ref('stg_products') }} p
left join {{ ref('department_price_assumptions') }} pr
       on p.department_id = pr.department_id

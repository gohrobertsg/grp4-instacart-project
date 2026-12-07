-- Market basket: product pairs among the 200 best sellers, bought together >= 300 times
-- in a deterministic 25% sample of orders (mod(order_id, 4) = 0), with support, confidence and lift.
with top as (
    select product_id from {{ ref('mart_product_performance') }} where units_rank <= 200
),
lines as (
    select order_id, product_id from {{ ref('fct_order_items') }}
    where mod(order_id, 4) = 0 and product_id in (select product_id from top)
),
n_orders as (
    select count(distinct order_id) as n from {{ ref('fct_order_items') }} where mod(order_id, 4) = 0
),
single as (select product_id, count(*) as cnt from lines group by 1),
pair as (
    select a.product_id as product_a_id, b.product_id as product_b_id, count(*) as pair_orders
    from lines a join lines b on a.order_id = b.order_id and a.product_id < b.product_id
    group by 1, 2
    having count(*) >= 300
)
select
    pair.product_a_id, pa.product_name as product_a, pa.aisle as aisle_a, pa.department as department_a,
    pair.product_b_id, pb.product_name as product_b, pb.aisle as aisle_b, pb.department as department_b,
    pa.aisle = pb.aisle                                       as same_aisle,
    pair.pair_orders,
    round(pair.pair_orders / n.n, 5)                          as support,
    round(pair.pair_orders / sa.cnt, 4)                       as confidence_a_to_b,
    round(pair.pair_orders / sb.cnt, 4)                       as confidence_b_to_a,
    round({{ to_float('pair.pair_orders * n.n') }} / (sa.cnt * sb.cnt), 2) as lift
from pair
join single sa on sa.product_id = pair.product_a_id
join single sb on sb.product_id = pair.product_b_id
join {{ ref('dim_product') }} pa on pa.product_id = pair.product_a_id
join {{ ref('dim_product') }} pb on pb.product_id = pair.product_b_id
cross join n_orders n

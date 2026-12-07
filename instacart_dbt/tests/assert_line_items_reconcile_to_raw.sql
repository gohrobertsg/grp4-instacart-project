-- Completeness check: no order lines lost or invented between raw and the fact table.
with raw_n as (
    select (select count(*) from {{ source('raw', 'order_products_prior') }})
         + (select count(*) from {{ source('raw', 'order_products_train') }}) as n
),
fct_n as (select count(*) as n from {{ ref('fct_order_items') }})
select raw_n.n as raw_lines, fct_n.n as fact_lines
from raw_n, fct_n
where raw_n.n <> fct_n.n

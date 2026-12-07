-- Products enriched with aisle + department names (denormalised for the star schema).
select
    p.product_id,
    trim(p.product_name)                                   as product_name,
    p.aisle_id,
    coalesce(a.aisle, 'unknown')                           as aisle,
    p.department_id,
    coalesce(d.department, 'unknown')                      as department,
    (d.department = 'missing' or a.aisle = 'missing')      as is_uncategorised,
    {{ regex_contains('lower(p.product_name)', '\\borganic\\b') }} as is_organic
from {{ source('raw', 'products') }} p
left join {{ source('raw', 'aisles') }}      a on p.aisle_id = a.aisle_id
left join {{ source('raw', 'departments') }} d on p.department_id = d.department_id
where p.product_id is not null

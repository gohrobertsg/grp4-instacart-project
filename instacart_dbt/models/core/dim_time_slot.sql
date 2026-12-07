-- DIMENSION: weekly time slot (day-of-week x hour = 168 rows).
-- Instacart gives no calendar dates, only day-of-week and hour. We assume
-- order_dow 0 = Sunday (the most widely used interpretation; volume peaks on 0 and 1,
-- consistent with weekend grocery shopping).
with slots as (
    select {{ series_col('d', 'dow') }} as dow, {{ series_col('h', 'hour') }} as hour
    from {{ int_series(0, 6, 'd', 'dow') }}
    cross join {{ int_series(0, 23, 'h', 'hour') }}
)
select
    {{ to_int('dow * 24 + hour') }}                                    as time_slot_key,
    {{ to_int('dow') }}                                                as order_dow,
    {{ to_int('hour') }}                                               as order_hour_of_day,
    case dow when 0 then 'Sunday' when 1 then 'Monday' when 2 then 'Tuesday'
             when 3 then 'Wednesday' when 4 then 'Thursday' when 5 then 'Friday'
             else 'Saturday' end                                       as day_name,
    dow in (0, 6)                                                      as is_weekend,
    case when hour between 5 and 11  then 'Morning (5-11)'
         when hour between 12 and 16 then 'Afternoon (12-16)'
         when hour between 17 and 21 then 'Evening (17-21)'
         else 'Night (22-4)' end                                       as day_part
from slots

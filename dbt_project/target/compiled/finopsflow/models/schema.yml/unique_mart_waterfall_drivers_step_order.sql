
    
    

select
    step_order as unique_field,
    count(*) as n_records

from "finopsflow"."analytics"."mart_waterfall_drivers"
where step_order is not null
group by step_order
having count(*) > 1



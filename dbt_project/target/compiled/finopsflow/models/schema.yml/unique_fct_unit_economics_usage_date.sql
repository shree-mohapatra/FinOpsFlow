
    
    

select
    usage_date as unique_field,
    count(*) as n_records

from "finopsflow"."analytics"."fct_unit_economics"
where usage_date is not null
group by usage_date
having count(*) > 1



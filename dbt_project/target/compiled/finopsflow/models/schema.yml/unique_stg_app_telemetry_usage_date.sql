
    
    

select
    usage_date as unique_field,
    count(*) as n_records

from "finopsflow"."analytics"."stg_app_telemetry"
where usage_date is not null
group by usage_date
having count(*) > 1



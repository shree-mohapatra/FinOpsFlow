
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    

select
    usage_date as unique_field,
    count(*) as n_records

from "finopsflow"."analytics"."stg_app_telemetry"
where usage_date is not null
group by usage_date
having count(*) > 1



  
  
      
    ) dbt_internal_test
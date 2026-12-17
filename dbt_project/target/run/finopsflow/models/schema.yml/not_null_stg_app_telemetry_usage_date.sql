
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select usage_date
from "finopsflow"."analytics"."stg_app_telemetry"
where usage_date is null



  
  
      
    ) dbt_internal_test
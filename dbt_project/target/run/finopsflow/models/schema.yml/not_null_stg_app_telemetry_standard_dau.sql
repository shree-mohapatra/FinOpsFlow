
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select standard_dau
from "finopsflow"."analytics"."stg_app_telemetry"
where standard_dau is null



  
  
      
    ) dbt_internal_test
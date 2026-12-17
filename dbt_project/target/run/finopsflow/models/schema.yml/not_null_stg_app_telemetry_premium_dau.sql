
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select premium_dau
from "finopsflow"."analytics"."stg_app_telemetry"
where premium_dau is null



  
  
      
    ) dbt_internal_test
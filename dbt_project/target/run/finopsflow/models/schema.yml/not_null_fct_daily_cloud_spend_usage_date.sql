
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select usage_date
from "finopsflow"."analytics"."fct_daily_cloud_spend"
where usage_date is null



  
  
      
    ) dbt_internal_test
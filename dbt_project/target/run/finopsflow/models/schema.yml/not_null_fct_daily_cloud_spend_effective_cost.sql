
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select effective_cost
from "finopsflow"."analytics"."fct_daily_cloud_spend"
where effective_cost is null



  
  
      
    ) dbt_internal_test
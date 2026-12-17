
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select effective_cost
from "finopsflow"."analytics"."stg_focus_billing"
where effective_cost is null



  
  
      
    ) dbt_internal_test
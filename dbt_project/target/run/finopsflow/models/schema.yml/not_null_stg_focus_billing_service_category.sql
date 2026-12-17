
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select service_category
from "finopsflow"."analytics"."stg_focus_billing"
where service_category is null



  
  
      
    ) dbt_internal_test
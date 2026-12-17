
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select provider_name
from "finopsflow"."analytics"."stg_focus_billing"
where provider_name is null



  
  
      
    ) dbt_internal_test
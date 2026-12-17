
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select cost_per_standard_user
from "finopsflow"."analytics"."fct_unit_economics"
where cost_per_standard_user is null



  
  
      
    ) dbt_internal_test
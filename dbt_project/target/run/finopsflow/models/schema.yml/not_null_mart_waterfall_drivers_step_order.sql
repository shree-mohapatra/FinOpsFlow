
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select step_order
from "finopsflow"."analytics"."mart_waterfall_drivers"
where step_order is null



  
  
      
    ) dbt_internal_test
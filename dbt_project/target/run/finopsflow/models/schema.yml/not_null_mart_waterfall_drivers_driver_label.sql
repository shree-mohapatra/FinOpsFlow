
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select driver_label
from "finopsflow"."analytics"."mart_waterfall_drivers"
where driver_label is null



  
  
      
    ) dbt_internal_test
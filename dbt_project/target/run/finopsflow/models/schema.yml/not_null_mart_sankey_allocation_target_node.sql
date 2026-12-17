
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select target_node
from "finopsflow"."analytics"."mart_sankey_allocation"
where target_node is null



  
  
      
    ) dbt_internal_test
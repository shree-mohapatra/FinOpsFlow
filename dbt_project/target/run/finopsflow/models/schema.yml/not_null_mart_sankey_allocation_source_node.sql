
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select source_node
from "finopsflow"."analytics"."mart_sankey_allocation"
where source_node is null



  
  
      
    ) dbt_internal_test
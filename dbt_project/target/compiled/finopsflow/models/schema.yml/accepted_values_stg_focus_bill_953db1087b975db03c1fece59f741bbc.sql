
    
    

with all_values as (

    select
        provider_name as value_field,
        count(*) as n_records

    from "finopsflow"."analytics"."stg_focus_billing"
    group by provider_name

)

select *
from all_values
where value_field not in (
    'AWS','Azure','GCP'
)



with source as (

    select * from {{ ref('src_crm_opportunities') }}

)

select
    trim(opportunity_id)   as opportunity_id,
    trim(opportunity_name) as opportunity_name,
    trim(owner_id)         as owner_id,
    amount,
    {{ to_utc("created_at") }} as created_at,  -- CRM exports UTC -> timezone-aware
    is_test_record
from source

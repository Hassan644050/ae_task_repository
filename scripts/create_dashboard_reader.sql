-- Read-only login for the dashboard (Streamlit Cloud).
-- Run ONCE in the Neon SQL Editor, connected to database sale_opportunity_v1 as neondb_owner.
-- Replace the password placeholder first; never commit the real password.

create role dashboard_reader with login password '<choose-a-strong-password>';

-- Can connect to the database and see the marts schema, nothing else.
grant connect on database sale_opportunity_v1 to dashboard_reader;
grant usage on schema marts to dashboard_reader;

-- Table access. dbt re-applies this on every build via the model's `grants` config
-- (set DASHBOARD_READER_ROLE=dashboard_reader in .env), because dbt recreates the table.
grant select on marts.fct_sales_pipeline_health to dashboard_reader;

-- Check: should list only SELECT on fct_sales_pipeline_health.
select table_schema, table_name, privilege_type
from information_schema.role_table_grants
where grantee = 'dashboard_reader';

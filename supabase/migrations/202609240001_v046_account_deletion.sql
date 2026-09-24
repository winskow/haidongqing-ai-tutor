-- V0.46 production-readiness: atomic account deletion.
-- Shared admissions datasets are intentionally outside the deletion scope.

create or replace function public.delete_app_account(p_user_id uuid)
returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_supabase_user_ids uuid[];
begin
  if not exists (select 1 from public.app_users where id = p_user_id) then
    raise exception 'account_not_found';
  end if;

  select coalesce(array_agg(provider_subject::uuid), array[]::uuid[])
    into v_supabase_user_ids
  from public.account_identities
  where user_id = p_user_id
    and provider = 'supabase'
    and provider_subject ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$';

  delete from public.app_users where id = p_user_id;

  if cardinality(v_supabase_user_ids) > 0 then
    delete from auth.users where id = any(v_supabase_user_ids);
  end if;
end;
$$;

revoke all on function public.delete_app_account(uuid) from public;
grant execute on function public.delete_app_account(uuid) to service_role;

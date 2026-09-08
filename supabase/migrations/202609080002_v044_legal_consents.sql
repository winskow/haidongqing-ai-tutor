-- V0.44 隐私、用户协议、未成年人保护和 AI 使用说明的版本化同意记录。
create table public.legal_consents (
  user_id uuid primary key references public.app_users(id) on delete cascade,
  policy_version text not null check (char_length(policy_version) between 1 and 50),
  age_group text not null check (age_group in ('adult', 'minor_14_plus', 'minor_under_14')),
  guardian_confirmed boolean not null default false,
  accepted_documents jsonb not null,
  accepted_at timestamptz not null default now(),
  check (age_group <> 'minor_under_14' or guardian_confirmed)
);

alter table public.legal_consents enable row level security;

create policy "legal_consents_select_own" on public.legal_consents for select
using ((select auth.uid()) = user_id);

revoke all on table public.legal_consents from anon, authenticated;
grant select on table public.legal_consents to authenticated;
grant all on table public.legal_consents to service_role;

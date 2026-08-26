-- V0.4 APP + 微信小程序：统一内部账号、登录身份、会员权益与 AI 用量台账

create table public.app_users (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 现有 Supabase 用户沿用原 UUID，因此既有档案、成绩与聊天数据无需搬迁。
insert into public.app_users(id)
select id from auth.users
on conflict (id) do nothing;

create table public.account_identities (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.app_users(id) on delete cascade,
  provider text not null check (provider in ('demo', 'supabase', 'wechat_miniprogram')),
  provider_subject text not null,
  email text,
  created_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  unique (provider, provider_subject)
);

insert into public.account_identities(user_id, provider, provider_subject, email)
select id, 'supabase', id::text, email from auth.users
on conflict (provider, provider_subject) do nothing;

create index account_identities_user_idx on public.account_identities(user_id);

create table public.entitlements (
  user_id uuid primary key references public.app_users(id) on delete cascade,
  tier text not null default 'free' check (tier in ('free', 'plus', 'pro')),
  status text not null default 'active' check (status in ('active', 'paused', 'expired')),
  ai_daily_message_limit integer not null default 20 check (ai_daily_message_limit >= 0),
  updated_at timestamptz not null default now()
);

insert into public.entitlements(user_id)
select id from public.app_users
on conflict (user_id) do nothing;

create table public.ai_usage_daily (
  user_id uuid not null references public.app_users(id) on delete cascade,
  usage_date date not null default current_date,
  message_count integer not null default 0 check (message_count >= 0),
  input_chars bigint not null default 0 check (input_chars >= 0),
  output_chars bigint not null default 0 check (output_chars >= 0),
  updated_at timestamptz not null default now(),
  primary key (user_id, usage_date)
);

-- 业务数据从“只能属于 Supabase Auth 用户”升级为“属于统一 App 用户”。
alter table public.profiles drop constraint if exists profiles_user_id_fkey;
alter table public.exam_records drop constraint if exists exam_records_user_id_fkey;
alter table public.tutor_conversations drop constraint if exists tutor_conversations_user_id_fkey;
alter table public.learning_goals drop constraint if exists learning_goals_user_id_fkey;
alter table public.study_tasks drop constraint if exists study_tasks_user_id_fkey;
alter table public.weekly_reviews drop constraint if exists weekly_reviews_user_id_fkey;
alter table public.memory_settings drop constraint if exists memory_settings_user_id_fkey;
alter table public.student_memories drop constraint if exists student_memories_user_id_fkey;
alter table public.conversation_summaries drop constraint if exists conversation_summaries_user_id_fkey;

alter table public.profiles add constraint profiles_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;
alter table public.exam_records add constraint exam_records_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;
alter table public.tutor_conversations add constraint tutor_conversations_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;
alter table public.learning_goals add constraint learning_goals_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;
alter table public.study_tasks add constraint study_tasks_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;
alter table public.weekly_reviews add constraint weekly_reviews_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;
alter table public.memory_settings add constraint memory_settings_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;
alter table public.student_memories add constraint student_memories_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;
alter table public.conversation_summaries add constraint conversation_summaries_user_id_fkey foreign key (user_id) references public.app_users(id) on delete cascade;

create or replace function public.record_ai_usage(
  p_user_id uuid,
  p_input_chars integer,
  p_output_chars integer
) returns void
language sql
security definer
set search_path = ''
as $$
  insert into public.ai_usage_daily(user_id, usage_date, message_count, input_chars, output_chars, updated_at)
  values (p_user_id, current_date, 1, greatest(p_input_chars, 0), greatest(p_output_chars, 0), now())
  on conflict (user_id, usage_date) do update set
    message_count = public.ai_usage_daily.message_count + 1,
    input_chars = public.ai_usage_daily.input_chars + excluded.input_chars,
    output_chars = public.ai_usage_daily.output_chars + excluded.output_chars,
    updated_at = now();
$$;

revoke all on function public.record_ai_usage(uuid, integer, integer) from public;
grant execute on function public.record_ai_usage(uuid, integer, integer) to service_role;

alter table public.app_users enable row level security;
alter table public.account_identities enable row level security;
alter table public.entitlements enable row level security;
alter table public.ai_usage_daily enable row level security;

create policy "app_users_select_own" on public.app_users for select
using ((select auth.uid()) = id);
create policy "account_identities_select_own" on public.account_identities for select
using ((select auth.uid()) = user_id);
create policy "entitlements_select_own" on public.entitlements for select
using ((select auth.uid()) = user_id);
create policy "ai_usage_daily_select_own" on public.ai_usage_daily for select
using ((select auth.uid()) = user_id);

create trigger app_users_set_updated_at before update on public.app_users
for each row execute function public.set_updated_at();
create trigger entitlements_set_updated_at before update on public.entitlements
for each row execute function public.set_updated_at();

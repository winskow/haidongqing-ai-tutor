-- 海冬青 AI Tutor V0.1
create extension if not exists pgcrypto;

create type public.grade_level as enum ('高一', '高二', '高三');
create type public.message_role as enum ('user', 'assistant');
create type public.item_status as enum ('pending', 'in_progress', 'completed', 'cancelled');

create table public.profiles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references auth.users(id) on delete cascade,
  nickname text not null check (char_length(nickname) between 1 and 50),
  grade public.grade_level,
  province text,
  subject_combination text,
  current_total_score numeric(6,2) check (current_total_score between 0 and 1000),
  rank integer check (rank > 0),
  total_students integer check (total_students > 0),
  target_university text,
  target_major text,
  daily_study_minutes integer check (daily_study_minutes between 0 and 1440),
  weakest_subject text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (rank is null or total_students is null or rank <= total_students)
);

create table public.exam_records (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  exam_name text not null,
  exam_date date not null,
  total_score numeric(6,2) check (total_score >= 0),
  rank integer check (rank > 0),
  total_students integer check (total_students > 0),
  created_at timestamptz not null default now(),
  check (rank is null or total_students is null or rank <= total_students)
);

create table public.subject_scores (
  id uuid primary key default gen_random_uuid(),
  exam_record_id uuid not null references public.exam_records(id) on delete cascade,
  subject text not null,
  score numeric(6,2) not null check (score >= 0),
  full_score numeric(6,2) not null check (full_score > 0 and score <= full_score),
  unique (exam_record_id, subject)
);

create table public.tutor_conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null default '和我的 Tutor 聊聊',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.tutor_messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.tutor_conversations(id) on delete cascade,
  role public.message_role not null,
  content text not null check (char_length(content) between 1 and 20000),
  created_at timestamptz not null default now()
);

create table public.learning_goals (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  goal_type text not null,
  title text not null,
  target_date date,
  status public.item_status not null default 'pending',
  created_at timestamptz not null default now()
);

create table public.study_tasks (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null,
  subject text,
  scheduled_date date not null,
  estimated_minutes integer check (estimated_minutes > 0 and estimated_minutes <= 1440),
  status public.item_status not null default 'pending',
  created_at timestamptz not null default now()
);

create index exam_records_user_date_idx on public.exam_records(user_id, exam_date desc);
create index tutor_conversations_user_updated_idx on public.tutor_conversations(user_id, updated_at desc);
create index tutor_messages_conversation_created_idx on public.tutor_messages(conversation_id, created_at);
create index learning_goals_user_idx on public.learning_goals(user_id);
create index study_tasks_user_date_idx on public.study_tasks(user_id, scheduled_date);

create function public.set_updated_at() returns trigger language plpgsql security invoker set search_path = '' as $$
begin new.updated_at = now(); return new; end;
$$;
create trigger profiles_set_updated_at before update on public.profiles for each row execute function public.set_updated_at();
create trigger conversations_set_updated_at before update on public.tutor_conversations for each row execute function public.set_updated_at();

alter table public.profiles enable row level security;
alter table public.exam_records enable row level security;
alter table public.subject_scores enable row level security;
alter table public.tutor_conversations enable row level security;
alter table public.tutor_messages enable row level security;
alter table public.learning_goals enable row level security;
alter table public.study_tasks enable row level security;

create policy "profiles_select_own" on public.profiles for select using ((select auth.uid()) = user_id);
create policy "profiles_insert_own" on public.profiles for insert with check ((select auth.uid()) = user_id);
create policy "profiles_update_own" on public.profiles for update using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "profiles_delete_own" on public.profiles for delete using ((select auth.uid()) = user_id);

create policy "exam_records_own" on public.exam_records for all using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "subject_scores_select_own" on public.subject_scores for select using (exists (select 1 from public.exam_records e where e.id = exam_record_id and e.user_id = (select auth.uid())));
create policy "subject_scores_insert_own" on public.subject_scores for insert with check (exists (select 1 from public.exam_records e where e.id = exam_record_id and e.user_id = (select auth.uid())));
create policy "subject_scores_update_own" on public.subject_scores for update using (exists (select 1 from public.exam_records e where e.id = exam_record_id and e.user_id = (select auth.uid()))) with check (exists (select 1 from public.exam_records e where e.id = exam_record_id and e.user_id = (select auth.uid())));
create policy "subject_scores_delete_own" on public.subject_scores for delete using (exists (select 1 from public.exam_records e where e.id = exam_record_id and e.user_id = (select auth.uid())));

create policy "conversations_own" on public.tutor_conversations for all using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "messages_select_own" on public.tutor_messages for select using (exists (select 1 from public.tutor_conversations c where c.id = conversation_id and c.user_id = (select auth.uid())));
create policy "messages_insert_own" on public.tutor_messages for insert with check (exists (select 1 from public.tutor_conversations c where c.id = conversation_id and c.user_id = (select auth.uid())));
create policy "messages_update_own" on public.tutor_messages for update using (exists (select 1 from public.tutor_conversations c where c.id = conversation_id and c.user_id = (select auth.uid()))) with check (exists (select 1 from public.tutor_conversations c where c.id = conversation_id and c.user_id = (select auth.uid())));
create policy "messages_delete_own" on public.tutor_messages for delete using (exists (select 1 from public.tutor_conversations c where c.id = conversation_id and c.user_id = (select auth.uid())));

create policy "learning_goals_own" on public.learning_goals for all using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "study_tasks_own" on public.study_tasks for all using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- V0.2 目标闭环：考试 → 目标 → 差距 → 七天计划 → 复盘

alter table public.learning_goals
  add column if not exists target_university text,
  add column if not exists target_major text,
  add column if not exists target_total_score numeric(6,2) check (target_total_score between 0 and 1500),
  add column if not exists target_rank integer check (target_rank > 0),
  add column if not exists updated_at timestamptz not null default now();

create unique index if not exists learning_goals_one_current_per_user_idx
  on public.learning_goals(user_id);

create table public.subject_targets (
  id uuid primary key default gen_random_uuid(),
  goal_id uuid not null references public.learning_goals(id) on delete cascade,
  subject text not null,
  target_score numeric(6,2) not null check (target_score > 0),
  full_score numeric(6,2) not null check (full_score > 0 and target_score <= full_score),
  unique (goal_id, subject)
);

alter table public.study_tasks
  add column if not exists content text,
  add column if not exists actual_minutes integer check (actual_minutes between 0 and 1440),
  add column if not exists result_note text,
  add column if not exists source_reason text,
  add column if not exists completed_at timestamptz;

create table public.weekly_reviews (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  week_start date not null,
  task_completion_rate numeric(5,2) not null check (task_completion_rate between 0 and 100),
  study_minutes integer not null default 0 check (study_minutes >= 0),
  score_closeness numeric(5,2) not null check (score_closeness between 0 and 100),
  continuity numeric(5,2) not null check (continuity between 0 and 100),
  goal_achievement_index numeric(5,2) not null check (goal_achievement_index between 0 and 100),
  summary text not null,
  created_at timestamptz not null default now(),
  unique (user_id, week_start)
);

create trigger learning_goals_set_updated_at before update on public.learning_goals
for each row execute function public.set_updated_at();

alter table public.subject_targets enable row level security;
alter table public.weekly_reviews enable row level security;

create policy "subject_targets_select_own" on public.subject_targets for select
using (exists (select 1 from public.learning_goals g where g.id = goal_id and g.user_id = (select auth.uid())));
create policy "subject_targets_insert_own" on public.subject_targets for insert
with check (exists (select 1 from public.learning_goals g where g.id = goal_id and g.user_id = (select auth.uid())));
create policy "subject_targets_update_own" on public.subject_targets for update
using (exists (select 1 from public.learning_goals g where g.id = goal_id and g.user_id = (select auth.uid())))
with check (exists (select 1 from public.learning_goals g where g.id = goal_id and g.user_id = (select auth.uid())));
create policy "subject_targets_delete_own" on public.subject_targets for delete
using (exists (select 1 from public.learning_goals g where g.id = goal_id and g.user_id = (select auth.uid())));

create policy "weekly_reviews_own" on public.weekly_reviews for all
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

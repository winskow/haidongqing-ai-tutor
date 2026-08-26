-- V0.4 账号绑定：APP 生成一次性绑定码，微信小程序认领后原子合并账号

create table public.account_link_codes (
  id uuid primary key default gen_random_uuid(),
  target_user_id uuid not null references public.app_users(id) on delete cascade,
  code_hash text not null unique,
  expires_at timestamptz not null,
  used_at timestamptz,
  created_at timestamptz not null default now()
);

create index account_link_codes_expiry_idx
  on public.account_link_codes(expires_at, used_at);

alter table public.account_link_codes enable row level security;

create policy "account_link_codes_select_own" on public.account_link_codes for select
using ((select auth.uid()) = target_user_id);

create or replace function public.claim_account_link_code(
  p_source_user_id uuid,
  p_code_hash text
) returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_target_user_id uuid;
begin
  select target_user_id into v_target_user_id
  from public.account_link_codes
  where code_hash = p_code_hash
    and used_at is null
    and expires_at > now()
  for update;

  if v_target_user_id is null then
    raise exception 'invalid_or_expired_link_code';
  end if;
  if v_target_user_id = p_source_user_id then
    raise exception 'cannot_merge_same_account';
  end if;
  perform 1 from public.app_users where id = p_source_user_id for update;
  if not found then
    raise exception 'source_account_not_found';
  end if;
  perform 1 from public.app_users where id = v_target_user_id for update;
  if not found then
    raise exception 'target_account_not_found';
  end if;

  update public.account_link_codes
  set used_at = now()
  where code_hash = p_code_hash and used_at is null;

  if exists (select 1 from public.profiles where user_id = p_source_user_id) then
    if exists (select 1 from public.profiles where user_id = v_target_user_id) then
      update public.profiles as target set
        grade = coalesce(target.grade, source.grade),
        province = coalesce(nullif(target.province, ''), source.province),
        subject_combination = coalesce(nullif(target.subject_combination, ''), source.subject_combination),
        current_total_score = coalesce(target.current_total_score, source.current_total_score),
        rank = coalesce(target.rank, source.rank),
        total_students = coalesce(target.total_students, source.total_students),
        target_university = coalesce(nullif(target.target_university, ''), source.target_university),
        target_major = coalesce(nullif(target.target_major, ''), source.target_major),
        daily_study_minutes = coalesce(target.daily_study_minutes, source.daily_study_minutes),
        weakest_subject = coalesce(nullif(target.weakest_subject, ''), source.weakest_subject),
        updated_at = now()
      from public.profiles as source
      where target.user_id = v_target_user_id and source.user_id = p_source_user_id;
      delete from public.profiles where user_id = p_source_user_id;
    else
      update public.profiles set user_id = v_target_user_id, updated_at = now()
      where user_id = p_source_user_id;
    end if;
  end if;

  if exists (select 1 from public.learning_goals where user_id = p_source_user_id) then
    if exists (select 1 from public.learning_goals where user_id = v_target_user_id) then
      delete from public.learning_goals where user_id = p_source_user_id;
    else
      update public.learning_goals set user_id = v_target_user_id, updated_at = now()
      where user_id = p_source_user_id;
    end if;
  end if;

  insert into public.weekly_reviews(
    id, user_id, week_start, task_completion_rate, study_minutes,
    score_closeness, continuity, goal_achievement_index, summary, created_at
  )
  select gen_random_uuid(), v_target_user_id, week_start, task_completion_rate,
    study_minutes, score_closeness, continuity, goal_achievement_index, summary, created_at
  from public.weekly_reviews where user_id = p_source_user_id
  on conflict (user_id, week_start) do update set
    task_completion_rate = greatest(public.weekly_reviews.task_completion_rate, excluded.task_completion_rate),
    study_minutes = greatest(public.weekly_reviews.study_minutes, excluded.study_minutes),
    score_closeness = greatest(public.weekly_reviews.score_closeness, excluded.score_closeness),
    continuity = greatest(public.weekly_reviews.continuity, excluded.continuity),
    goal_achievement_index = greatest(public.weekly_reviews.goal_achievement_index, excluded.goal_achievement_index);
  delete from public.weekly_reviews where user_id = p_source_user_id;

  insert into public.memory_settings(user_id, enabled, updated_at)
  select v_target_user_id, enabled, now()
  from public.memory_settings where user_id = p_source_user_id
  on conflict (user_id) do update set
    enabled = public.memory_settings.enabled and excluded.enabled,
    updated_at = now();
  delete from public.memory_settings where user_id = p_source_user_id;

  delete from public.student_memories as source
  using public.student_memories as target
  where source.user_id = p_source_user_id
    and target.user_id = v_target_user_id
    and source.fingerprint = target.fingerprint;
  update public.student_memories set user_id = v_target_user_id, updated_at = now()
  where user_id = p_source_user_id;

  insert into public.entitlements(user_id, tier, status, ai_daily_message_limit, updated_at)
  select v_target_user_id, tier, status, ai_daily_message_limit, now()
  from public.entitlements where user_id = p_source_user_id
  on conflict (user_id) do update set
    tier = case greatest(
      case public.entitlements.tier when 'pro' then 2 when 'plus' then 1 else 0 end,
      case excluded.tier when 'pro' then 2 when 'plus' then 1 else 0 end
    ) when 2 then 'pro' when 1 then 'plus' else 'free' end,
    status = case when public.entitlements.status = 'active' or excluded.status = 'active' then 'active' else public.entitlements.status end,
    ai_daily_message_limit = greatest(public.entitlements.ai_daily_message_limit, excluded.ai_daily_message_limit),
    updated_at = now();
  delete from public.entitlements where user_id = p_source_user_id;

  insert into public.ai_usage_daily(user_id, usage_date, message_count, input_chars, output_chars, updated_at)
  select v_target_user_id, usage_date, message_count, input_chars, output_chars, now()
  from public.ai_usage_daily where user_id = p_source_user_id
  on conflict (user_id, usage_date) do update set
    message_count = public.ai_usage_daily.message_count + excluded.message_count,
    input_chars = public.ai_usage_daily.input_chars + excluded.input_chars,
    output_chars = public.ai_usage_daily.output_chars + excluded.output_chars,
    updated_at = now();
  delete from public.ai_usage_daily where user_id = p_source_user_id;

  update public.tutor_conversations set user_id = v_target_user_id where user_id = p_source_user_id;
  update public.exam_records set user_id = v_target_user_id where user_id = p_source_user_id;
  update public.study_tasks set user_id = v_target_user_id where user_id = p_source_user_id;
  update public.conversation_summaries set user_id = v_target_user_id where user_id = p_source_user_id;
  update public.account_identities set user_id = v_target_user_id, last_seen_at = now()
  where user_id = p_source_user_id;
  update public.account_link_codes set target_user_id = v_target_user_id
  where target_user_id = p_source_user_id;

  delete from public.app_users where id = p_source_user_id;
  return v_target_user_id;
end;
$$;

revoke all on function public.claim_account_link_code(uuid, text) from public;
grant execute on function public.claim_account_link_code(uuid, text) to service_role;

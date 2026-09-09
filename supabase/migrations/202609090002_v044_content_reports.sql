-- V0.44 AI 生成内容举报闭环：用户只能举报自己会话中的 AI 回答。

create table if not exists public.content_reports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.app_users(id) on delete cascade,
  message_id uuid not null references public.tutor_messages(id) on delete cascade,
  reason text not null check (reason in ('inaccurate', 'harmful', 'privacy', 'other')),
  detail text check (detail is null or char_length(detail) <= 1000),
  status text not null default 'pending' check (status in ('pending', 'reviewed', 'resolved')),
  created_at timestamptz not null default now(),
  unique (user_id, message_id)
);

create index if not exists content_reports_status_created_idx
  on public.content_reports(status, created_at desc);

alter table public.content_reports enable row level security;

drop policy if exists "content_reports_select_own" on public.content_reports;
create policy "content_reports_select_own" on public.content_reports
  for select using ((select auth.uid()) = user_id);

drop policy if exists "content_reports_insert_own" on public.content_reports;
create policy "content_reports_insert_own" on public.content_reports
  for insert with check (
    (select auth.uid()) = user_id
    and exists (
      select 1 from public.tutor_messages m
      join public.tutor_conversations c on c.id = m.conversation_id
      where m.id = message_id and m.role = 'assistant' and c.user_id = (select auth.uid())
    )
  );

-- Account linking moves conversations before deleting the source account. Keep
-- reports with their conversation owner instead of losing them to ON DELETE CASCADE.
create or replace function public.reassign_content_reports_before_user_delete()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  update public.content_reports as report
  set user_id = conversation.user_id
  from public.tutor_messages as message
  join public.tutor_conversations as conversation
    on conversation.id = message.conversation_id
  where report.user_id = old.id
    and report.message_id = message.id
    and conversation.user_id <> old.id;
  return old;
end;
$$;

drop trigger if exists reassign_content_reports_before_user_delete on public.app_users;
create trigger reassign_content_reports_before_user_delete
before delete on public.app_users
for each row execute function public.reassign_content_reports_before_user_delete();

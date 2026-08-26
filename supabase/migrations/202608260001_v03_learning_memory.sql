-- V0.3 分层学习记忆：原始对话保留，模型只读取滚动摘要和少量相关记忆

create table public.memory_settings (
  user_id uuid primary key references auth.users(id) on delete cascade,
  enabled boolean not null default true,
  updated_at timestamptz not null default now()
);

create table public.student_memories (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  memory_type text not null check (memory_type in (
    'learning_preference', 'learning_difficulty', 'study_habit',
    'motivation', 'commitment', 'other'
  )),
  subject text,
  content text not null check (char_length(content) between 2 and 300),
  importance integer not null default 3 check (importance between 1 and 5),
  confidence numeric(4,3) not null default 0.8 check (confidence between 0 and 1),
  source_conversation_id uuid references public.tutor_conversations(id) on delete set null,
  source_message_id uuid references public.tutor_messages(id) on delete set null,
  fingerprint text not null,
  is_active boolean not null default true,
  expires_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, fingerprint)
);

create table public.conversation_summaries (
  conversation_id uuid primary key references public.tutor_conversations(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  summary text not null check (char_length(summary) <= 1200),
  processed_message_count integer not null default 0 check (processed_message_count >= 0),
  updated_at timestamptz not null default now()
);

create index student_memories_user_active_idx
  on public.student_memories(user_id, is_active, importance desc, updated_at desc);
create index conversation_summaries_user_idx
  on public.conversation_summaries(user_id, updated_at desc);

alter table public.memory_settings enable row level security;
alter table public.student_memories enable row level security;
alter table public.conversation_summaries enable row level security;

create policy "memory_settings_own" on public.memory_settings for all
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

create policy "student_memories_own" on public.student_memories for all
using ((select auth.uid()) = user_id)
with check ((select auth.uid()) = user_id);

create policy "conversation_summaries_own" on public.conversation_summaries for all
using (
  (select auth.uid()) = user_id
  and exists (
    select 1 from public.tutor_conversations c
    where c.id = conversation_id and c.user_id = (select auth.uid())
  )
)
with check (
  (select auth.uid()) = user_id
  and exists (
    select 1 from public.tutor_conversations c
    where c.id = conversation_id and c.user_id = (select auth.uid())
  )
);

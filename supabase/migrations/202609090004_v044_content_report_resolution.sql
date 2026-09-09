-- V0.44 AI 举报运营处置与用户可见结果。

alter table public.content_reports
  add column if not exists resolution_message text,
  add column if not exists reviewed_at timestamptz,
  add column if not exists resolved_at timestamptz;

update public.content_reports
set reviewed_at = case when status in ('reviewed', 'resolved') then coalesce(reviewed_at, created_at) else null end,
    resolved_at = case when status = 'resolved' then coalesce(resolved_at, created_at) else null end;

alter table public.content_reports
  drop constraint if exists content_reports_resolution_message_length_check,
  drop constraint if exists content_reports_resolution_time_check;

alter table public.content_reports
  add constraint content_reports_resolution_message_length_check
    check (resolution_message is null or char_length(resolution_message) <= 1000),
  add constraint content_reports_resolution_time_check
    check (
      (status = 'pending' and reviewed_at is null and resolved_at is null)
      or (status = 'reviewed' and reviewed_at is not null and resolved_at is null)
      or (status = 'resolved' and reviewed_at is not null and resolved_at is not null)
    );

comment on column public.content_reports.resolution_message is
  '运营审核后向举报用户展示的处置说明，不用于保存内部审核备注';

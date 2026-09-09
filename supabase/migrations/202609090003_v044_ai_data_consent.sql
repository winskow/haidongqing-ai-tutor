-- V0.44 第三方 AI 数据处理单独同意与未满14周岁首发限制。

alter table public.legal_consents
  add column if not exists ai_data_consent boolean not null default false,
  add column if not exists ai_data_consent_at timestamptz;

alter table public.legal_consents
  drop constraint if exists legal_consents_ai_data_consent_age_check,
  drop constraint if exists legal_consents_ai_data_consent_time_check;

alter table public.legal_consents
  add constraint legal_consents_ai_data_consent_age_check
    check (age_group <> 'minor_under_14' or not ai_data_consent),
  add constraint legal_consents_ai_data_consent_time_check
    check (
      (ai_data_consent and ai_data_consent_at is not null)
      or (not ai_data_consent and ai_data_consent_at is null)
    );

comment on column public.legal_consents.ai_data_consent is
  '用户是否单独同意把本次问题和必要的去标识化学习上下文发送给已披露的 AI 服务商';

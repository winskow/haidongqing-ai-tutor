-- V0.20 江苏省教育考试院 2024-2026 普通类本科批次平行志愿投档线扩展。
-- 江苏不直接发布最低位次，保留官方六项同分排序指标的可读摘要。
alter table public.admission_historical_results
  add column tie_breaker text;

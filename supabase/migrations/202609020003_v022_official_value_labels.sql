-- V0.22 山东、北京、上海官方投档数据扩展。
-- 保留“前50”“580分及以上”等非精确官方原文，避免伪造精确值。
alter table public.admission_historical_results
  add column if not exists min_score_text text,
  add column if not exists min_rank_text text;

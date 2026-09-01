-- V0.19 广东省教育考试院 2024-2026 本科普通类历史/物理正式投档数据扩展。
-- 大体量官方数据由受控导入任务写入；此迁移只补充广东官方表特有的投档人数。
alter table public.admission_historical_results
  add column admitted_count integer check (admitted_count is null or admitted_count >= 0);

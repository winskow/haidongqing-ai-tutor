-- V0.18 浙江省教育考试院 2024-2026 普通类平行投档历史数据结构。
-- 大体量官方数据由受控导入任务写入，不把 75,000 行静态数据塞进迁移文件。
create table public.admission_source_documents (
  id text primary key,
  province_code text not null,
  admission_year integer not null check (admission_year >= 2020),
  batch text not null,
  title text not null,
  page_url text not null unique,
  download_url text not null,
  file_sha256 text not null check (length(file_sha256) = 64),
  file_size integer not null check (file_size > 0),
  row_count integer not null check (row_count >= 0),
  retrieved_at timestamptz not null,
  data_status text not null check (data_status in ('official', 'expired'))
);

create table public.admission_historical_results (
  id text primary key,
  source_document_id text not null references public.admission_source_documents(id) on delete cascade,
  province_code text not null,
  admission_year integer not null check (admission_year >= 2020),
  batch text not null,
  source_row integer not null check (source_row >= 2),
  university_code text not null,
  university_name text not null,
  major_code text not null,
  major_name text not null,
  plan_count integer check (plan_count is null or plan_count >= 0),
  min_score numeric,
  min_rank integer check (min_rank is null or min_rank > 0),
  data_status text not null check (data_status in ('official', 'expired')),
  unique (source_document_id, source_row)
);

create index admission_history_lookup_idx on public.admission_historical_results
  (province_code, admission_year desc, university_name, major_name, min_rank);
create index admission_history_source_idx on public.admission_historical_results
  (source_document_id, source_row);

alter table public.admission_source_documents enable row level security;
alter table public.admission_historical_results enable row level security;
create policy "authenticated users can read admission sources"
  on public.admission_source_documents for select to authenticated using (true);
create policy "authenticated users can read admission history"
  on public.admission_historical_results for select to authenticated using (true);

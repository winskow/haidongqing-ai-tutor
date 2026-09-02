-- V0.21 浙江省教育考试院 2024-2026 普通类官方分段线。
-- 页面快照哈希与结构化分数线一并保存；页面变化时导入器会停止并等待人工复核。
create table public.admission_score_line_sources (
  id text primary key,
  province_code text not null,
  admission_year integer not null check (admission_year >= 2020),
  title text not null,
  page_url text not null unique,
  page_sha256 text not null check (length(page_sha256) = 64),
  page_size integer not null check (page_size > 0),
  line_count integer not null check (line_count >= 0),
  retrieved_at timestamptz not null,
  data_status text not null check (data_status in ('official', 'expired'))
);

create table public.admission_score_lines (
  id text primary key,
  source_id text not null references public.admission_score_line_sources(id) on delete cascade,
  province_code text not null,
  admission_year integer not null check (admission_year >= 2020),
  category text not null,
  line_type text not null,
  line_name text not null,
  score numeric not null check (score between 0 and 1500),
  note text,
  data_status text not null check (data_status in ('official', 'expired')),
  unique (source_id, line_type)
);

create index admission_score_lines_lookup_idx on public.admission_score_lines
  (province_code, admission_year desc, line_type);

alter table public.admission_score_line_sources enable row level security;
alter table public.admission_score_lines enable row level security;
create policy "authenticated users can read admission score line sources"
  on public.admission_score_line_sources for select to authenticated using (true);
create policy "authenticated users can read admission score lines"
  on public.admission_score_lines for select to authenticated using (true);

insert into public.admission_score_line_sources (
  id, province_code, admission_year, title, page_url, page_sha256,
  page_size, line_count, retrieved_at, data_status
) values
  ('zj-score-lines-2024','ZJ',2024,'2024年浙江省普通高校招生各类别分数线','https://www.zjzs.net/art/2024/6/25/art_45_9746.html','cb01a1a7478d2d080dfba082af8020895e5290a7edfa95f2018ddb54111b4a00',67567,3,'2026-09-02T08:57:07Z','official'),
  ('zj-score-lines-2025','ZJ',2025,'2025年浙江省普通高校招生各类别分数线','https://www.zjzs.net/art/2025/6/25/art_45_11370.html','3efaa921cb248c07d8d9b317c8ae47343a74704d372d83e43cde899c87c0af51',69594,3,'2026-09-02T08:57:07Z','official'),
  ('zj-score-lines-2026','ZJ',2026,'2026年浙江省普通高校招生各类别分数线','https://www.zjzs.net/art/2026/6/25/art_45_12449.html','ecbb3531e9dfed98bb6ae4e31a18d5e9979fe789e04bdad39f7bf6648a5a0550',69180,3,'2026-09-02T08:57:07Z','official');

insert into public.admission_score_lines (
  id, source_id, province_code, admission_year, category, line_type,
  line_name, score, note, data_status
) values
  ('zj-score-lines-2024-ordinary_first_section','zj-score-lines-2024','ZJ',2024,'普通类','ordinary_first_section','第一段',492,null,'official'),
  ('zj-score-lines-2024-ordinary_second_section','zj-score-lines-2024','ZJ',2024,'普通类','ordinary_second_section','第二段',269,null,'official'),
  ('zj-score-lines-2024-special_type_control','zj-score-lines-2024','ZJ',2024,'普通类','special_type_control','特殊类型招生控制线',595,'用于强基计划、军校等提前录取或特殊类型招生的招生录取','official'),
  ('zj-score-lines-2025-ordinary_first_section','zj-score-lines-2025','ZJ',2025,'普通类','ordinary_first_section','第一段',490,null,'official'),
  ('zj-score-lines-2025-ordinary_second_section','zj-score-lines-2025','ZJ',2025,'普通类','ordinary_second_section','第二段',268,null,'official'),
  ('zj-score-lines-2025-special_type_control','zj-score-lines-2025','ZJ',2025,'普通类','special_type_control','特殊类型招生控制线',592,'用于强基计划、军校等提前录取或特殊类型招生的招生录取','official'),
  ('zj-score-lines-2026-ordinary_first_section','zj-score-lines-2026','ZJ',2026,'普通类','ordinary_first_section','第一段',494,null,'official'),
  ('zj-score-lines-2026-ordinary_second_section','zj-score-lines-2026','ZJ',2026,'普通类','ordinary_second_section','第二段',266,null,'official'),
  ('zj-score-lines-2026-special_type_control','zj-score-lines-2026','ZJ',2026,'普通类','special_type_control','特殊类型招生控制线',594,'用于强基计划、军校等提前录取或特殊类型招生的招生录取','official');

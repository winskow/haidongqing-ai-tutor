-- V0.5 可扩展省级志愿目录。首批仅含浙江功能演示数据，不得作为真实报考依据。
create table public.admission_programs (
  id text primary key,
  province_code text not null,
  admission_year integer not null check (admission_year >= 2020),
  batch text not null,
  university_code text not null,
  university_name text not null,
  major_code text not null,
  major_name text not null,
  city text,
  university_type text,
  education_level text not null,
  required_subjects jsonb not null default '[]'::jsonb,
  requirement_mode text not null check (requirement_mode in ('all', 'any', 'none')),
  plan_count integer check (plan_count is null or plan_count >= 0),
  tuition integer check (tuition is null or tuition >= 0),
  min_score numeric,
  min_rank integer check (min_rank is null or min_rank > 0),
  source_label text not null,
  source_url text,
  data_status text not null check (data_status in ('demo', 'official', 'expired')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (province_code, admission_year, university_code, major_code)
);

create index admission_programs_lookup_idx
  on public.admission_programs (province_code, admission_year, min_rank);
create index admission_programs_university_idx
  on public.admission_programs (province_code, university_name);

alter table public.admission_programs enable row level security;
create policy "authenticated users can read admission catalog"
  on public.admission_programs for select to authenticated using (true);

insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('zj-demo-001','ZJ',2026,'普通类平行录取','D001','钱塘理工大学（演示）','001','计算机科学与技术','杭州','理工','本科','["物理","化学"]','all',20,6000,642,13000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('zj-demo-002','ZJ',2026,'普通类平行录取','D001','钱塘理工大学（演示）','002','智能科学与技术','杭州','理工','本科','["物理","化学"]','all',24,6000,635,14500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('zj-demo-003','ZJ',2026,'普通类平行录取','D002','东海财经学院（演示）','001','会计学','宁波','财经','本科','[]','none',35,5500,628,16000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('zj-demo-004','ZJ',2026,'普通类平行录取','D003','浙西师范学院（演示）','001','汉语言文学（师范）','金华','师范','本科','[]','none',30,4800,620,18000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('zj-demo-005','ZJ',2026,'普通类平行录取','D004','宁波工程示范学院（演示）','001','电子信息工程','宁波','理工','本科','["物理","化学"]','all',45,6000,610,20500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('zj-demo-006','ZJ',2026,'普通类平行录取','D005','山海医科大学（演示）','001','临床医学','温州','医药','本科','["物理","化学"]','all',18,6900,648,12000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('zj-demo-007','ZJ',2026,'普通类平行录取','D006','之江政法学院（演示）','001','法学','杭州','政法','本科','[]','none',28,5300,632,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('zj-demo-008','ZJ',2026,'普通类平行录取','D007','越州人文学院（演示）','001','新闻传播学类','绍兴','综合','本科','["政治","历史"]','any',40,5200,605,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('zj-demo-009','ZJ',2026,'普通类平行录取','D008','湖城应用大学（演示）','001','数据科学与大数据技术','湖州','综合','本科','["物理","化学"]','all',50,6000,598,25000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  min_score = excluded.min_score,
  min_rank = excluded.min_rank,
  required_subjects = excluded.required_subjects,
  data_status = excluded.data_status,
  updated_at = now();

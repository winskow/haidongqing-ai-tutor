-- V0.13 吉林省试点。所有院校、分数和位次均为虚构演示数据。
insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  choice_group_code, major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('jl-demo-001','JL',2026,'本科批','K001','松江科技大学（演示）','105','001','计算机科学与技术','长春','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jl-demo-002','JL',2026,'本科批','K002','北国工程大学（演示）','106','001','人工智能','吉林','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jl-demo-003','JL',2026,'本科批','K003','长白山应用大学（演示）','104','001','电子信息工程','延边','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jl-demo-004','JL',2026,'本科批','K004','春城财经学院（演示）','101','001','会计学','长春','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jl-demo-005','JL',2026,'本科批','K005','松辽师范学院（演示）','102','001','汉语言文学（师范）','四平','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jl-demo-006','JL',2026,'本科批','K006','图们人文学院（演示）','101','001','新闻传播学类','延吉','综合','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  choice_group_code = excluded.choice_group_code, required_subjects = excluded.required_subjects,
  min_score = excluded.min_score, min_rank = excluded.min_rank, data_status = excluded.data_status,
  updated_at = now();

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-jl-2026-rules','JL','吉林','吉林省2026年普通高考志愿填报及录取时间安排','普通类本科批设置50个院校专业组平行志愿，每组设置6个专业并可选择服从调剂。','2026-06-15','吉林省教育考试院','https://www.jleea.com.cn/site1/xiangqingye/202704/',true,true,'official'),
  ('article-jl-2026-guide','JL','志愿填报','吉林省2026年普通高考志愿填报核心要点问答','查看志愿准备、权威资料、位次定位、院校专业组选择与模拟填报建议。','2026-06-16','吉林省教育考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260616/2293813805.html',true,false,'official')
on conflict (id) do update set
  category = excluded.category, title = excluded.title, summary = excluded.summary,
  published_at = excluded.published_at, source_name = excluded.source_name,
  source_url = excluded.source_url, is_official = excluded.is_official,
  is_pinned = excluded.is_pinned, data_status = excluded.data_status, updated_at = now();

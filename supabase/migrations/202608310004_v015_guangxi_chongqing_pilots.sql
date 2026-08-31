-- V0.15 广西、重庆试点。所有院校、分数和位次均为虚构演示数据。
insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  choice_group_code, major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('gx-demo-001','GX',2026,'本科普通批','X001','桂海科技大学（演示）','005','001','软件工程','南宁','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gx-demo-002','GX',2026,'本科普通批','X002','漓江工程大学（演示）','006','001','人工智能','桂林','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gx-demo-003','GX',2026,'本科普通批','X003','北部湾应用大学（演示）','004','001','电子信息工程','北海','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gx-demo-004','GX',2026,'本科普通批','X004','邕城财经学院（演示）','001','001','会计学','南宁','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gx-demo-005','GX',2026,'本科普通批','X005','桂西师范学院（演示）','002','001','汉语言文学（师范）','百色','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gx-demo-006','GX',2026,'本科普通批','X006','八桂人文学院（演示）','001','001','法学','柳州','政法','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('cq-demo-001','CQ',2026,'本科批','V001','山城科技大学（演示）',null,'001','计算机科学与技术','重庆','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('cq-demo-002','CQ',2026,'本科批','V002','两江工程大学（演示）',null,'001','人工智能','重庆','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('cq-demo-003','CQ',2026,'本科批','V003','巴渝应用大学（演示）',null,'001','电子信息工程','重庆','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('cq-demo-004','CQ',2026,'本科批','V004','渝商财经学院（演示）',null,'001','金融学','重庆','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('cq-demo-005','CQ',2026,'本科批','V005','三峡师范学院（演示）',null,'001','汉语言文学（师范）','万州','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('cq-demo-006','CQ',2026,'本科批','V006','嘉陵人文学院（演示）',null,'001','法学','重庆','政法','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  choice_group_code = excluded.choice_group_code, required_subjects = excluded.required_subjects,
  min_score = excluded.min_score, min_rank = excluded.min_rank, data_status = excluded.data_status,
  updated_at = now();

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-gx-2026-rules','GX','广西','广西2026年普通高校招生政策百问百答','本科普通批设置40个院校专业组，每组设置20个专业和专业组内调剂选项。','2026-06-26','广西招生考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260626/2293847304.html',true,true,'official'),
  ('article-gx-2026-plan','GX','志愿填报','广西2026年普通高校招生考试和录取工作方案','查看物理、历史首选科目分列、院校专业组编制和各批次投档安排。','2026-06-05','广西壮族自治区教育厅','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260605/2293582513.html',true,false,'official'),
  ('article-cq-2026-rules','CQ','重庆','重庆市2026年普通高等学校招生工作实施办法','本科批设置96个专业平行志愿，以“1个专业（类）+1个学校”为一个志愿。','2026-04-30','重庆市教育委员会','https://jw.cq.gov.cn/zwgk/zfxxgkml/zcwj/gfxwj/202604/t20260430_15650419.html',true,true,'official'),
  ('article-cq-2026-guide','CQ','志愿填报','重庆市2026年普通高校招生工作实施办法政策问答','查看96个本科专业平行志愿、批次设置和官方填报注意事项。','2026-06-01','重庆市人民政府','https://www.cq.gov.cn/zwgk/zfxxgkml/zcwd/cqs2026nptgdxxzsgzssbf/',true,false,'official')
on conflict (id) do update set
  category = excluded.category, title = excluded.title, summary = excluded.summary,
  published_at = excluded.published_at, source_name = excluded.source_name,
  source_url = excluded.source_url, is_official = excluded.is_official,
  is_pinned = excluded.is_pinned, data_status = excluded.data_status, updated_at = now();

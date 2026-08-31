-- V0.12 四川、陕西试点。所有院校、分数和位次均为虚构演示数据。
insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  choice_group_code, major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('sc-demo-001','SC',2026,'本科批次B段','C001','锦江科技大学（演示）','105','001','计算机科学与技术','成都','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sc-demo-002','SC',2026,'本科批次B段','C002','天府工程大学（演示）','106','001','人工智能','成都','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sc-demo-003','SC',2026,'本科批次B段','C003','川南应用大学（演示）','104','001','电子信息工程','宜宾','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sc-demo-004','SC',2026,'本科批次B段','C004','蜀都财经学院（演示）','101','001','金融学','成都','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sc-demo-005','SC',2026,'本科批次B段','C005','嘉陵师范学院（演示）','102','001','汉语言文学（师范）','南充','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sc-demo-006','SC',2026,'本科批次B段','C006','剑门人文学院（演示）','101','001','法学','广元','政法','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sn-demo-001','SN',2026,'本科批','Q001','关中科技大学（演示）','105','001','软件工程','西安','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sn-demo-002','SN',2026,'本科批','Q002','长安工程大学（演示）','106','001','智能制造工程','西安','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sn-demo-003','SN',2026,'本科批','Q003','渭水应用大学（演示）','104','001','数据科学与大数据技术','咸阳','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sn-demo-004','SN',2026,'本科批','Q004','秦商财经学院（演示）','101','001','会计学','西安','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sn-demo-005','SN',2026,'本科批','Q005','延河师范学院（演示）','102','001','历史学（师范）','延安','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sn-demo-006','SN',2026,'本科批','Q006','汉水人文学院（演示）','101','001','新闻传播学类','汉中','综合','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  choice_group_code = excluded.choice_group_code, required_subjects = excluded.required_subjects,
  min_score = excluded.min_score, min_rank = excluded.min_rank, data_status = excluded.data_status,
  updated_at = now();

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-sc-2026-rules','SC','四川','四川省2026年普通高校招生工作通知','本科批次B段设置45个院校专业组，每组设置6个专业并可选择服从调剂。','2026-04-17','四川省教育考试院','https://www.sceea.cn/Html/202604/Newsdetail_4767.html',true,true,'official'),
  ('article-sc-2026-guide','SC','志愿填报','四川省2026年普通高考志愿填报操作指南','查看45个院校专业组填报进度、组内专业选择和服从调剂操作。','2026-06-25','四川省教育考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260625/2293847136.html',true,false,'official'),
  ('article-sn-2026-rules','SN','陕西','陕西省2026年普通高校招生本科批志愿设置','本科批实行平行志愿，设置45个院校专业组，每组设置6个专业和组内调剂选项。','2026-06-10','陕西省教育考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260610/2293720689.html',true,true,'official'),
  ('article-sn-2026-guide','SN','志愿填报','陕西省教育考试院2026年志愿填报提醒','官方建议按查计划、读章程、预填表、早提交、再确认五步完成志愿填报。','2026-06-25','陕西省教育考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260625/2293847207.html',true,false,'official')
on conflict (id) do update set
  category = excluded.category, title = excluded.title, summary = excluded.summary,
  published_at = excluded.published_at, source_name = excluded.source_name,
  source_url = excluded.source_url, is_official = excluded.is_official,
  is_pinned = excluded.is_pinned, data_status = excluded.data_status, updated_at = now();

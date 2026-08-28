-- V0.11 江西、辽宁试点。所有院校、分数和位次均为虚构演示数据。
insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  choice_group_code, major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('jx-demo-001','JX',2026,'本科批','J001','赣江科技大学（演示）','105','001','计算机科学与技术','南昌','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jx-demo-002','JX',2026,'本科批','J002','庐山工程大学（演示）','106','001','智能制造工程','九江','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jx-demo-003','JX',2026,'本科批','J003','瓷都应用大学（演示）','104','001','数据科学与大数据技术','景德镇','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jx-demo-004','JX',2026,'本科批','J004','洪城财经学院（演示）','101','001','会计学','南昌','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jx-demo-005','JX',2026,'本科批','J005','井冈师范学院（演示）','102','001','汉语言文学（师范）','吉安','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('jx-demo-006','JX',2026,'本科批','J006','章贡人文学院（演示）','101','001','法学','赣州','政法','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('ln-demo-001','LN',2026,'本科批','L001','辽河科技大学（演示）',null,'001','软件工程','沈阳','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('ln-demo-002','LN',2026,'本科批','L002','滨城工程大学（演示）',null,'001','人工智能','大连','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('ln-demo-003','LN',2026,'本科批','L003','渤海应用大学（演示）',null,'001','电子信息工程','锦州','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('ln-demo-004','LN',2026,'本科批','L004','盛京财经学院（演示）',null,'001','金融学','沈阳','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('ln-demo-005','LN',2026,'本科批','L005','辽西师范学院（演示）',null,'001','历史学（师范）','朝阳','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('ln-demo-006','LN',2026,'本科批','L006','鸭绿江人文学院（演示）',null,'001','新闻传播学类','丹东','综合','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  choice_group_code = excluded.choice_group_code, required_subjects = excluded.required_subjects,
  min_score = excluded.min_score, min_rank = excluded.min_rank, data_status = excluded.data_status,
  updated_at = now();

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-jx-2026-rules','JX','江西','江西省2026年普通高考志愿填报及投档规则','本科批设置45个院校专业组平行志愿，每组设置6个专业并选择是否服从调剂。','2026-06-15','江西省教育考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260615/2293810225.html',true,true,'official'),
  ('article-jx-2026-simulation','JX','志愿填报','江西省2026年普通高考模拟志愿填报公告','查看模拟填报时间、普通高考综合管理平台和操作演示入口。','2026-06-05','江西省教育考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260605/2293582787.html',true,false,'official'),
  ('article-ln-2026-rules','LN','辽宁','辽宁省2026年普通高等学校招生简章','本科批设置112个“专业+学校”平行志愿，考生可填满或选择填报其中部分志愿。','2026-03-04','辽宁招生考试之窗','https://gaokao.chsi.com.cn/gkxx/zc/ss/202603/20260304/2293449167.html',true,true,'official'),
  ('article-ln-2026-guide','LN','志愿填报','辽宁省2026年普通高校招生志愿填报须知','查看112个本科批志愿设置、填报系统操作、密码管理和招生章程核对要求。','2026-06-22','辽宁招生考试之窗','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260622/2293833143.html',true,false,'official')
on conflict (id) do update set
  category = excluded.category, title = excluded.title, summary = excluded.summary,
  published_at = excluded.published_at, source_name = excluded.source_name,
  source_url = excluded.source_url, is_official = excluded.is_official,
  is_pinned = excluded.is_pinned, data_status = excluded.data_status, updated_at = now();

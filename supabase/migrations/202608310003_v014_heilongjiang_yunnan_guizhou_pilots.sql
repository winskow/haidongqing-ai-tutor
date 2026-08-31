-- V0.14 黑龙江、云南、贵州试点。所有院校、分数和位次均为虚构演示数据。
insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  choice_group_code, major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('hl-demo-001','HL',2026,'普通本科批','B001','北疆科技大学（演示）','005','001','计算机科学与技术','哈尔滨','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('hl-demo-002','HL',2026,'普通本科批','B002','松花江工程大学（演示）','006','001','人工智能','哈尔滨','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('hl-demo-003','HL',2026,'普通本科批','B003','冰城应用大学（演示）','004','001','电子信息工程','齐齐哈尔','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('hl-demo-004','HL',2026,'普通本科批','B004','龙商财经学院（演示）','001','001','会计学','哈尔滨','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('hl-demo-005','HL',2026,'普通本科批','B005','牡丹江师范学院（演示）','002','001','汉语言文学（师范）','牡丹江','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('hl-demo-006','HL',2026,'普通本科批','B006','三江人文学院（演示）','001','001','新闻传播学类','佳木斯','综合','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('yn-demo-001','YN',2026,'本科批','Y001','滇池科技大学（演示）','005','001','软件工程','昆明','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('yn-demo-002','YN',2026,'本科批','Y002','云岭工程大学（演示）','006','001','智能制造工程','昆明','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('yn-demo-003','YN',2026,'本科批','Y003','洱海应用大学（演示）','004','001','数据科学与大数据技术','大理','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('yn-demo-004','YN',2026,'本科批','Y004','滇商财经学院（演示）','001','001','金融学','昆明','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('yn-demo-005','YN',2026,'本科批','Y005','红河师范学院（演示）','002','001','汉语言文学（师范）','红河','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('yn-demo-006','YN',2026,'本科批','Y006','苍山人文学院（演示）','001','001','法学','大理','政法','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gz-demo-001','GZ',2026,'本科批','G001','黔中科技大学（演示）',null,'001','计算机科学与技术','贵阳','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gz-demo-002','GZ',2026,'本科批','G002','乌江工程大学（演示）',null,'001','人工智能','遵义','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gz-demo-003','GZ',2026,'本科批','G003','苗岭应用大学（演示）',null,'001','电子信息工程','黔东南','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gz-demo-004','GZ',2026,'本科批','G004','筑城财经学院（演示）',null,'001','会计学','贵阳','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gz-demo-005','GZ',2026,'本科批','G005','黔北师范学院（演示）',null,'001','历史学（师范）','遵义','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gz-demo-006','GZ',2026,'本科批','G006','梵净山人文学院（演示）',null,'001','新闻传播学类','铜仁','综合','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  choice_group_code = excluded.choice_group_code, required_subjects = excluded.required_subjects,
  min_score = excluded.min_score, min_rank = excluded.min_rank, data_status = excluded.data_status,
  updated_at = now();

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-hl-2026-rules','HL','黑龙江','黑龙江省2026年普通高等学校招生工作规定','普通本科批设置45个院校专业组平行志愿，按物理类、历史类分别投档录取。','2026-04-15','黑龙江省招生考试院','https://www.hlj.gov.cn/hlj/c107857/202604/c00_31936434.shtml',true,true,'official'),
  ('article-hl-2026-guide','HL','志愿填报','黑龙江省2026年普通高校招生网上填报志愿考生须知','查看分阶段填报时间、院校专业组征集志愿和官方填报入口。','2026-06-17','黑龙江省招生考试院','https://www.hlj.gov.cn/hlj/c108427/202606/c00_31953030.shtml',true,false,'official'),
  ('article-yn-2026-rules','YN','云南','云南省2026年普通高校招生网上填报志愿考生须知','普通类本科批设置40个院校专业组，每组设置10个专业和服从调剂标志。','2026-06-26','云南省招生考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260626/2293847810.html',true,true,'official'),
  ('article-yn-2026-guide','YN','志愿填报','云南省2026年高考志愿填报百问百答','查看院校专业组设置、专项计划增设志愿、选科匹配和官方资料清单。','2026-06-29','云南省招生考试院','https://www.yn.gov.cn/hdjl/msgq/202606/t20260629_328259.html',true,false,'official'),
  ('article-gz-2026-rules','GZ','贵州','贵州省2026年高考志愿填报指南','普通类本科批以“1个专业（类）+1个院校”为志愿单位，设置96个专业（类）平行志愿。','2026-06-26','贵州省招生考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260626/2293847321.html',true,true,'official'),
  ('article-gz-2026-details','GZ','志愿填报','贵州省2026年普通高校招生工作实施细则','查看物理、历史科目组合分列投档、专业选科要求和各批次录取规定。','2026-04-14','贵州省招生考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202604/20260414/2293468279-9.html',true,false,'official')
on conflict (id) do update set
  category = excluded.category, title = excluded.title, summary = excluded.summary,
  published_at = excluded.published_at, source_name = excluded.source_name,
  source_url = excluded.source_url, is_official = excluded.is_official,
  is_pinned = excluded.is_pinned, data_status = excluded.data_status, updated_at = now();

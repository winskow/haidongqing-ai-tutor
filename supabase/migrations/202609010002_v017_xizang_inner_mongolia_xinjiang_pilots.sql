-- V0.17 西藏、内蒙古、新疆试点。所有院校、分数和位次均为虚构演示数据。
insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  choice_group_code, major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('xz-demo-001','XZ',2026,'本科一批','Z001','雅江科技大学（演示）',null,'001','计算机科学与技术','拉萨','理工','本科','["理科"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xz-demo-002','XZ',2026,'本科一批','Z002','雪域工程大学（演示）',null,'001','人工智能','拉萨','理工','本科','["理科"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xz-demo-003','XZ',2026,'本科一批','Z003','藏东应用大学（演示）',null,'001','电子信息工程','昌都','综合','本科','["理科"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xz-demo-004','XZ',2026,'本科一批','Z004','高原财经学院（演示）',null,'001','会计学','拉萨','财经','本科','["文科"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xz-demo-005','XZ',2026,'本科一批','Z005','雅砻师范学院（演示）',null,'001','汉语言文学（师范）','山南','师范','本科','["文科"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xz-demo-006','XZ',2026,'本科一批','Z006','珠峰人文学院（演示）',null,'001','法学','日喀则','政法','本科','["文科"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('nm-demo-001','NM',2026,'本科批','M001','草原科技大学（演示）','005','001','软件工程','呼和浩特','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('nm-demo-002','NM',2026,'本科批','M002','阴山工程大学（演示）','006','001','人工智能','包头','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('nm-demo-003','NM',2026,'本科批','M003','河套应用大学（演示）','004','001','电子信息工程','巴彦淖尔','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('nm-demo-004','NM',2026,'本科批','M004','青城财经学院（演示）','001','001','金融学','呼和浩特','财经','本科','["历史"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('nm-demo-005','NM',2026,'本科批','M005','蒙东师范学院（演示）','002','001','汉语言文学（师范）','通辽','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('nm-demo-006','NM',2026,'本科批','M006','北疆人文学院（演示）','001','001','法学','赤峰','政法','本科','["历史"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xj-demo-001','XJ',2026,'本科一批次','W001','天山科技大学（演示）',null,'001','计算机科学与技术','乌鲁木齐','理工','本科','["理科"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xj-demo-002','XJ',2026,'本科一批次','W002','绿洲工程大学（演示）',null,'001','人工智能','乌鲁木齐','理工','本科','["理科"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xj-demo-003','XJ',2026,'本科一批次','W003','伊犁应用大学（演示）',null,'001','电子信息工程','伊宁','综合','本科','["理科"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xj-demo-004','XJ',2026,'本科一批次','W004','西域财经学院（演示）',null,'001','会计学','乌鲁木齐','财经','本科','["文科"]','all',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xj-demo-005','XJ',2026,'本科一批次','W005','昆仑师范学院（演示）',null,'001','汉语言文学（师范）','喀什','师范','本科','["文科"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('xj-demo-006','XJ',2026,'本科一批次','W006','丝路人文学院（演示）',null,'001','法学','吐鲁番','政法','本科','["文科"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  choice_group_code = excluded.choice_group_code, required_subjects = excluded.required_subjects,
  min_score = excluded.min_score, min_rank = excluded.min_rank, data_status = excluded.data_status,
  updated_at = now();

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-xz-2026-rules','XZ','西藏','西藏自治区2026年普通高等学校招生规定','普通类继续采用文史、理工科类，平行志愿批次设置10个院校志愿，每校设置4个专业和专业服从调剂。','2026-06-05','西藏自治区教育考试院','https://jyj.lasa.gov.cn/jiaoyuju/tggs/202606/c98ca43fa68d439483cd5025df979248.shtml',true,true,'official'),
  ('article-xz-2026-plan','XZ','志愿填报','西藏自治区2026年普通高等学校招生计划','查看2026年在藏招生计划、录取批次和全部批次一次性填报安排。','2026-06-26','西藏自治区人民政府','https://www.xizang.gov.cn/xwzx_406/bmkx/202606/t20260626_547169.html',true,false,'official'),
  ('article-nm-2026-rules','NM','内蒙古','内蒙古自治区2026年普通高等学校招生工作规定','普通类按历史、物理分别编制计划，除本科提前批A段外采用60个院校专业组平行志愿。','2026-05-07','内蒙古自治区教育考试院','https://www.nm.zsks.cn/ztzl/pagkpt/zcgd/202605/t20260507_46367.html',true,true,'official'),
  ('article-nm-2026-guide','NM','志愿填报','内蒙古自治区2026年普通高校招生网上填报志愿和投档录取安排','查看60个院校专业组、每组12个专业、专业调剂选项和各批次录取时间。','2026-06-04','内蒙古自治区教育考试院','https://www.nm.zsks.cn/ztzl/pagkpt/zcgd/202606/t20260604_46401.html',true,false,'official'),
  ('article-xj-2026-rules','XJ','新疆','新疆维吾尔自治区2026年普通高校招生工作规定','本科一批、二批均设置18个院校平行志愿，每个院校志愿可填报6个专业。','2026-05-06','新疆教育考试院','https://www.xjzk.gov.cn/c/2026-05-06/495190.shtml',true,true,'official'),
  ('article-xj-2026-guide','XJ','志愿填报','新疆2026年普通高考志愿填报系统开通通知','查看正式填报时间、招生计划专业目录和新疆教育考试院官方填报入口。','2026-06-22','新疆教育考试院','https://www.xjzk.gov.cn/c/2026-06-22/495343.shtml',true,false,'official')
on conflict (id) do update set
  category = excluded.category, title = excluded.title, summary = excluded.summary,
  published_at = excluded.published_at, source_name = excluded.source_name,
  source_url = excluded.source_url, is_official = excluded.is_official,
  is_pinned = excluded.is_pinned, data_status = excluded.data_status, updated_at = now();

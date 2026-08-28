-- V0.9 北京、上海、天津试点。所有院校、分数和位次均为虚构演示数据。
insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  choice_group_code, major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('bj-demo-001','BJ',2026,'本科普通批','P001','京华科技大学（演示）','02','001','计算机科学与技术','北京','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('bj-demo-002','BJ',2026,'本科普通批','P002','燕都工程大学（演示）','03','001','人工智能','北京','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('bj-demo-003','BJ',2026,'本科普通批','P003','北辰应用大学（演示）','04','001','电子信息工程','北京','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('bj-demo-004','BJ',2026,'本科普通批','P004','长安财经学院（演示）','01','001','金融学','北京','财经','本科','[]','none',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('bj-demo-005','BJ',2026,'本科普通批','P005','蓟门师范学院（演示）','01','001','汉语言文学（师范）','北京','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('bj-demo-006','BJ',2026,'本科普通批','P006','首善人文学院（演示）','05','001','法学','北京','政法','本科','["政治"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sh-demo-001','SH',2026,'本科普通批次','S001','沪江科技大学（演示）','02','001','软件工程','上海','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sh-demo-002','SH',2026,'本科普通批次','S002','申城工程大学（演示）','03','001','智能制造工程','上海','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sh-demo-003','SH',2026,'本科普通批次','S003','浦江应用大学（演示）','04','001','数据科学与大数据技术','上海','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sh-demo-004','SH',2026,'本科普通批次','S004','海上财经学院（演示）','01','001','会计学','上海','财经','本科','[]','none',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sh-demo-005','SH',2026,'本科普通批次','S005','华亭师范学院（演示）','01','001','历史学（师范）','上海','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('sh-demo-006','SH',2026,'本科普通批次','S006','吴淞人文学院（演示）','05','001','新闻传播学类','上海','综合','本科','["政治"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('tj-demo-001','TJ',2026,'普通本科批次A阶段','T001','津门科技大学（演示）','02','001','计算机科学与技术','天津','理工','本科','["物理","化学"]','all',24,5200,623,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('tj-demo-002','TJ',2026,'普通本科批次A阶段','T002','海河工程大学（演示）','03','001','人工智能','天津','理工','本科','["物理","化学"]','all',28,5400,616,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('tj-demo-003','TJ',2026,'普通本科批次A阶段','T003','渤津应用大学（演示）','04','001','电子信息工程','天津','综合','本科','["物理","化学"]','all',32,5600,609,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('tj-demo-004','TJ',2026,'普通本科批次A阶段','T004','天开财经学院（演示）','01','001','金融学','天津','财经','本科','[]','none',36,5800,602,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('tj-demo-005','TJ',2026,'普通本科批次A阶段','T005','卫津师范学院（演示）','01','001','汉语言文学（师范）','天津','师范','本科','["历史"]','all',40,6000,595,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('tj-demo-006','TJ',2026,'普通本科批次A阶段','T006','沽上人文学院（演示）','05','001','法学','天津','政法','本科','["政治"]','all',44,6200,588,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  choice_group_code = excluded.choice_group_code, required_subjects = excluded.required_subjects,
  min_score = excluded.min_score, min_rank = excluded.min_rank, data_status = excluded.data_status,
  updated_at = now();

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-bj-2026-rules','BJ','北京','北京市2026年普通高校招生工作规定','本科普通批设置30个院校专业组平行志愿，每组一般设置6个专业和组内调剂选项。','2026-05-08','北京教育考试院','https://www.bjeea.cn/html/gkgz/tzgg/2026/0505/88114.html',true,true,'official'),
  ('article-bj-2026-filing','BJ','志愿填报','北京市2026年普通高等学校招生志愿填报须知','查看本科志愿填报时间、选科要求、专项计划与填报注意事项。','2026-06-15','北京教育考试院','https://bjksb.bjeea.cn/html/gkgz/tzgg/2026/0614/88216.html',true,false,'official'),
  ('article-sh-2026-rules','SH','上海','上海市2026年志愿填报与投档录取实施办法','本科普通批采用院校专业组平行志愿，考生须满足专业组的选考科目要求。','2026-04-02','上海市教育考试院','https://www.shmeea.edu.cn/page/02200/20260402/20155.html',true,true,'official'),
  ('article-sh-2026-filing','SH','志愿填报','上海市2026年本科普通批次征求志愿问答','本科普通批最多填报24个院校专业组，每组最多4个专业并填写愿否调剂。','2026-07-23','上海市教育考试院','https://www.shmeea.edu.cn/page/08000/20260723/20487.html',true,false,'official'),
  ('article-tj-2026-rules','TJ','天津','天津2026年普通本科批次志愿设置','普通本科A阶段设置50个平行院校专业组，每组设置6个专业和1个服从调剂志愿。','2026-06-23','天津市教育招生考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260623/2293841403.html',true,true,'official'),
  ('article-tj-2026-guide','TJ','志愿填报','天津2026高考志愿填报服务清单','汇总官方辅助系统、咨询周、模拟填报和招考信息发布渠道。','2026-06-12','天津市教育招生考试院','https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260612/2293726718.html',true,false,'official')
on conflict (id) do update set
  category = excluded.category, title = excluded.title, summary = excluded.summary,
  published_at = excluded.published_at, source_name = excluded.source_name,
  source_url = excluded.source_url, is_official = excluded.is_official,
  is_pinned = excluded.is_pinned, data_status = excluded.data_status, updated_at = now();

-- V0.7 广东、江苏规则试点与院校专业组字段。目录均为虚构演示数据。
alter table public.admission_programs
  add column if not exists choice_group_code text;

create index if not exists admission_programs_group_idx
  on public.admission_programs (province_code, admission_year, university_code, choice_group_code);

insert into public.admission_programs (
  id, province_code, admission_year, batch, university_code, university_name,
  choice_group_code, major_code, major_name, city, university_type, education_level,
  required_subjects, requirement_mode, plan_count, tuition, min_score, min_rank,
  source_label, source_url, data_status
) values
  ('gd-demo-001','GD',2026,'普通类本科批','G001','粤湾科技大学（演示）','201','001','计算机科学与技术','广州','理工','本科','["物理","化学"]','all',24,6500,635,13000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gd-demo-002','GD',2026,'普通类本科批','G001','粤湾科技大学（演示）','201','002','人工智能','广州','理工','本科','["物理","化学"]','all',20,6500,628,14500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gd-demo-003','GD',2026,'普通类本科批','G002','南粤工程学院（演示）','202','001','电子信息工程','深圳','理工','本科','["物理","化学"]','all',40,6000,610,20500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gd-demo-004','GD',2026,'普通类本科批','G003','珠江财经学院（演示）','101','001','会计学','佛山','财经','本科','["历史"]','all',36,5500,620,14000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gd-demo-005','GD',2026,'普通类本科批','G004','岭南政法学院（演示）','101','001','法学','广州','政法','本科','["历史"]','all',30,5600,612,16000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('gd-demo-006','GD',2026,'普通类本科批','G005','韩江师范学院（演示）','102','001','汉语言文学（师范）','潮州','师范','本科','["历史"]','all',42,5000,598,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('js-demo-001','JS',2026,'普通类本科批','J001','金陵科技大学（演示）','05','001','软件工程','南京','理工','本科','["物理","化学"]','all',25,6200,625,12500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('js-demo-002','JS',2026,'普通类本科批','J002','姑苏工程大学（演示）','03','001','智能制造工程','苏州','理工','本科','["物理","化学"]','all',32,6100,615,15000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('js-demo-003','JS',2026,'普通类本科批','J003','江海应用大学（演示）','04','001','数据科学与大数据技术','南通','综合','本科','["物理","化学"]','all',45,6000,595,22000,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('js-demo-004','JS',2026,'普通类本科批','J004','钟山财经学院（演示）','01','001','金融学','南京','财经','本科','["历史"]','all',34,5500,620,13500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('js-demo-005','JS',2026,'普通类本科批','J005','淮扬师范学院（演示）','02','001','历史学（师范）','扬州','师范','本科','["历史"]','all',30,5000,608,16500,'海冬青功能演示数据（非真实录取数据）',null,'demo'),
  ('js-demo-006','JS',2026,'普通类本科批','J006','彭城人文学院（演示）','01','001','新闻传播学类','徐州','综合','本科','["历史"]','all',38,5200,590,23000,'海冬青功能演示数据（非真实录取数据）',null,'demo')
on conflict (id) do update set
  choice_group_code = excluded.choice_group_code,
  required_subjects = excluded.required_subjects,
  min_score = excluded.min_score,
  min_rank = excluded.min_rank,
  data_status = excluded.data_status,
  updated_at = now();

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-gd-group-policy','GD','广东','广东夏季高考院校专业组与选考科目规则','普通类按物理、历史分别编制计划、划线和投档，考生须符合院校专业组的选考科目要求。',null,'广东省教育考试院','https://eea.gd.gov.cn/tzgg/content/post_2282163.html',true,true,'official'),
  ('article-gd-parallel-reference','GD','志愿填报','广东普通高校招生平行志愿投档规则参考','普通类本科和专科以院校专业组为志愿单位，每组设置专业志愿及服从调剂选项。',null,'广东省教育考试院','https://eea.gd.gov.cn/attachment/0/579/579760/4709685.pdf',true,false,'official'),
  ('article-js-2026-hot-questions','JS','江苏','江苏省2026年志愿填报热点问题','说明普通类本科院校专业组检索顺序、平行志愿原则、专业服从调剂及填报注意事项。','2026-07-25','江苏省教育考试院','https://www.jseea.cn/webfile/index/index_zkxx/2026-07-25/7486762353556459520.html',true,true,'official'),
  ('article-js-2026-second-stage','JS','志愿填报','江苏省2026年普通高校招生第二阶段志愿填报通告','查看专科批次志愿时间、填报流程、院校专业组和选考科目要求。','2026-07-25','江苏省教育考试院','https://www.jseea.cn/webfile/index/index_zkxx/2026-07-25/7486768708543582208.html',true,false,'official'),
  ('article-js-2026-reminder','JS','大事件','江苏省2026年普通高考考后提醒','关注成绩发布、分阶段志愿填报和录取查询等官方安排。','2026-06-10','江苏省教育考试院','https://www.jseea.cn/webfile/index/index_zkxx/2026-06-10/7470370318775750656.html',true,false,'official')
on conflict (id) do update set
  category = excluded.category,
  title = excluded.title,
  summary = excluded.summary,
  published_at = excluded.published_at,
  source_name = excluded.source_name,
  source_url = excluded.source_url,
  is_official = excluded.is_official,
  is_pinned = excluded.is_pinned,
  data_status = excluded.data_status,
  updated_at = now();

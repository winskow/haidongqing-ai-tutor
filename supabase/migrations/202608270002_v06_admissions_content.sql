-- V0.6 升学信息中心。只保存标题、摘要与来源链接，不镜像第三方文章正文。
create table public.admission_articles (
  id text primary key,
  province_code text,
  category text not null,
  title text not null,
  summary text not null,
  published_at date,
  source_name text not null,
  source_url text not null unique,
  is_official boolean not null default false,
  is_pinned boolean not null default false,
  data_status text not null check (data_status in ('official', 'editorial', 'expired')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index admission_articles_feed_idx
  on public.admission_articles (category, province_code, is_pinned desc, published_at desc);

alter table public.admission_articles enable row level security;
create policy "authenticated users can read admission articles"
  on public.admission_articles for select to authenticated using (data_status <> 'expired');

insert into public.admission_articles (
  id, province_code, category, title, summary, published_at, source_name,
  source_url, is_official, is_pinned, data_status
) values
  ('article-zj-2026-filing','ZJ','志愿填报','浙江省2026年普通高校招生网上填报志愿通知','查看普通类、艺术类、体育类及专项计划的志愿设置与填报时间。','2026-06-13','浙江省教育考试院','https://www.zjzs.net/art/2026/6/13/art_45_12375.html',true,true,'official'),
  ('article-zj-2026-faq','ZJ','热门','浙江省2026年高考招生志愿填报百问百答','涵盖招生计划查询、专业选择、录取流程、强基计划和三位一体等高频问题。','2026-06-17','浙江省教育考试院','https://www.zjzs.net/art/2026/6/17/art_45_12386.html',true,true,'official'),
  ('article-zj-2026-rules','ZJ','浙江','浙江普通类专业平行志愿规则说明','了解院校加专业的志愿单位、选考科目校验、位次定位和投档规则。','2026-06-17','浙江省教育考试院','https://www.zjzs.net/art/2026/6/17/art_159_12390.html',true,false,'official'),
  ('article-zj-2026-trinity','ZJ','综合评价','2026浙江三位一体招生报考要点','介绍试点高校、报考条件、综合测试和录取流程。','2026-03-05','浙江省教育考试院','https://www.zjzs.net/art/2026/3/5/art_30_12088.html',true,false,'official'),
  ('article-zj-2026-early','ZJ','高职提前','浙江部署2026三位一体和高职提前招生工作','关注高职提前招生规范、政策解读和试点高校信息。','2026-03-20','浙江省教育考试院','https://www.zjzs.net/art/2026/3/20/art_31_12138.html',true,false,'official'),
  ('article-2026-strong-base',null,'强基计划','2026年强基计划招生信息参考入口','查看高校强基计划招生简章、报名条件、考核与培养安排。','2026-04-15','教育部阳光高考信息平台','https://gaokao.chsi.com.cn/gkxx/qjjh/202604/20260415/2293461984.html',true,false,'official'),
  ('article-2026-military',null,'军警校','军队院校面向普通高中毕业生招生专题','集中查看各省军校报考流程、政治考核、面试体检和招生信息。',null,'教育部阳光高考信息平台','https://gaokao.chsi.com.cn/gkzt/jxzs',true,false,'official'),
  ('article-2026-antifraud',null,'大事件','防范假冒“阳光高考”“阳光志愿”APP或小程序','教育部门提醒考生认准官方网站和微信公众号，防范个人信息泄露与财产损失。','2026-06-26','中华人民共和国教育部','https://www.moe.gov.cn/jyb_xwfb/xw_zt/moe_357/2026/2026_zt08/mtbd/202606/t20260626_1441697.html',true,true,'official')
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

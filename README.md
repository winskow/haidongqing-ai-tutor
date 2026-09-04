# 海冬青升学 AI（APP + 微信小程序）

面向中国高中生的升学目标驱动型 AI 学习产品。V0.28 在既有 APP + 微信小程序、学习目标闭环和 AI Tutor 之上，完成全国31个内地省区市升学信息中心的策略覆盖，接入浙江、广东、江苏、山东、北京、上海、辽宁、湖南、广西、江西、湖北、河北省级教育考试机构官方投档数据，并结构化接入浙江 2024—2026 普通类分段线与特殊类型招生控制线。江西2026来源当前仅覆盖本科缺额院校专业组首次投档，其余范围在界面中明确区分。两端共享 FastAPI、统一账号、学习数据、省级规则、官方历史投档线、官方分段线、资讯、会员权益、AI 每日额度和长期学习记忆。

当前工程默认无需任何云端密钥即可运行：移动端进入 Demo Auth，FastAPI 使用 SQLite 和 `MockProvider`。配置 Supabase 后会自动切换为真实邮箱认证、PostgreSQL、Auth 与 RLS；AI 请求始终经过 FastAPI。

## 目录结构

```text
.
├─ apps/mobile/                 Expo + React Native + TypeScript + Expo Router
│  ├─ app/                     页面与路由
│  └─ src/                     组件、认证上下文、API、主题、类型
├─ apps/miniprogram/            Taro + React + TypeScript 微信小程序
│  └─ src/                     微信登录、学生建档、今日学习、AI Tutor
├─ packages/contracts/          APP/小程序共享的 TypeScript 数据契约
├─ services/api/               FastAPI
│  ├─ app/providers/           AIProvider / MockProvider / OpenAIProvider
│  ├─ app/repositories.py      SQLite / Supabase 数据仓库
│  └─ tests/                   API 闭环与用户隔离测试
├─ supabase/migrations/        PostgreSQL Schema、索引、RLS
├─ supabase/seed/              Seed 说明
├─ docs/                       架构与安全说明
└─ .env.example                完整变量清单
```

## 环境要求

- Node.js 20+（建议当前 LTS）
- pnpm 10+
- Python 3.11+
- Expo Go，或 Android Studio / Xcode（真机只需 Expo Go）
- 可选：Supabase CLI 2+

本仓库已锁定 Expo SDK 54、React Native 0.81、React 19、FastAPI 0.116。

## 快速启动：无密钥 Demo

### 1. 安装移动端依赖

在项目根目录执行：

```bash
pnpm install
```

### 2. 启动 FastAPI

Windows PowerShell：

```powershell
cd services/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

macOS / Linux：

```bash
cd services/api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

浏览器访问 `http://127.0.0.1:8000/health` 应看到 `status: ok`；开发 API 文档位于 `http://127.0.0.1:8000/docs`。

### 3. 配置并启动 App

复制 `apps/mobile/.env.example` 为 `apps/mobile/.env`。按运行设备设置 API 地址：

- Web / iOS Simulator：`http://127.0.0.1:8000`
- Android Emulator：`http://10.0.2.2:8000`
- 真机：`http://电脑局域网IP:8000`，手机与电脑需处于同一网络

然后执行：

```bash
pnpm --dir apps/mobile start
```

按终端提示用 Expo Go 扫码，或按 `a` / `i` / `w` 打开 Android、iOS、Web。Demo 模式可使用界面预填账号；档案、考试、目标、任务、复盘和聊天历史会持续保存在 API 的 `services/api/data/haidongqing.db`。

### 4. 构建微信小程序

复制 `apps/miniprogram/.env.example` 为 `apps/miniprogram/.env`，填写可通过 HTTPS 访问的 FastAPI 地址。然后执行：

```bash
pnpm mini:build
```

使用微信开发者工具导入 `apps/miniprogram` 目录；其中的 `project.config.json` 会把小程序根目录指向 `dist`。开发时执行 `pnpm mini` 可持续编译。

正式微信登录还需要：

1. 把 `apps/miniprogram/project.config.json` 中的 `touristappid` 替换为小程序 AppID。
2. 在服务端配置 `WECHAT_MINIPROGRAM_APP_ID`、`WECHAT_MINIPROGRAM_APP_SECRET` 和至少 32 字符的随机 `SESSION_SIGNING_KEY`。
3. 在微信公众平台配置 HTTPS request 合法域名；AppSecret 只能放在 FastAPI 服务端。

## 配置 Supabase

1. 新建 Supabase 项目。
2. 在 Authentication → Providers 启用 Email；开发时可按需要关闭邮件确认。
3. 从项目设置获取 Project URL、客户端 Publishable Key 和服务端 Service Role Key。
4. 复制并填写两份环境文件：

`apps/mobile/.env`：

```dotenv
EXPO_PUBLIC_SUPABASE_URL=https://xxx.supabase.co
EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_xxx
EXPO_PUBLIC_API_URL=http://127.0.0.1:8000
```

`services/api/.env`：

```dotenv
APP_ENV=development
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
AI_PROVIDER=mock
ALLOW_DEMO_AUTH=true
```

`SUPABASE_SERVICE_ROLE_KEY` 只能存在于 FastAPI 环境中，绝不能写入 `EXPO_PUBLIC_*` 或打包进 App。

### 运行 Migration

使用已关联的 Supabase CLI：

```bash
supabase login
supabase link --project-ref YOUR_PROJECT_REF
supabase db push
```

也可以在 Supabase SQL Editor 中按文件名顺序执行 `supabase/migrations` 下的全部 23 个 SQL 文件。V0.4 Migration 会把既有 Supabase 用户无损映射为内部统一账号；V0.5 创建跨省统一的院校专业年度目录；V0.18—V0.20 增加浙江、广东、江苏官方历史投档表；V0.21 增加浙江官方分段线；V0.22 为山东、北京、上海的非精确官方原文增加安全字段。开放云端升学中心前必须执行最新 Migration。

## Mock AI 与真实 AI

默认配置：

```dotenv
AI_PROVIDER=mock
OPENAI_API_KEY=
```

`MockProvider` 会读取服务端按 user_id 查询到的学生档案、最近三次考试、各科目标差距、今日任务和完成率，生成可验证的个性化回答。

切换 OpenAI：

```dotenv
AI_PROVIDER=openai
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-4.1-mini
```

重启 FastAPI 即可。业务层只依赖统一的 `AIProvider.generate_response()`；后续增加 Claude、Gemini、DeepSeek 或 Qwen 不需要修改路由或 Tutor 服务。若选择了未知 Provider 或未提供 Key，服务端自动回退到 Mock，不会阻塞 App。

## API

| Method | Path | 用途 |
|---|---|---|
| GET | `/health` | 健康状态、当前 Provider 与数据仓库 |
| POST | `/api/v1/auth/wechat` | 用微信临时 code 换取海冬青服务端会话 |
| GET | `/api/v1/account` | 获取统一账号、登录身份、会员和今日 AI 额度 |
| POST | `/api/v1/account/link-code` | 在 APP 端生成十分钟有效的一次性账号关联码 |
| POST | `/api/v1/account/link-code/claim` | 在微信小程序端核销关联码并原子合并账号数据 |
| GET | `/api/v1/admissions/provinces` | 获取已开放省份规则与官方政策来源 |
| GET | `/api/v1/admissions/hub` | 获取升学工具状态、资讯频道和官方来源摘要 |
| GET | `/api/v1/admissions/programs` | 按省份、年份和关键词查询院校专业目录 |
| GET | `/api/v1/admissions/history` | 获取带来源与原始行号的官方历史投档数据 |
| GET | `/api/v1/admissions/score-lines` | 获取带页面哈希与年份的官方批次/分段线 |
| POST | `/api/v1/admissions/recommendations` | 校验选考科目并按位次生成冲稳保候选池 |
| PUT | `/api/v1/profile` | 按 Token 用户创建或更新学生档案 |
| GET | `/api/v1/profile` | 获取自己的档案 |
| POST / GET | `/api/v1/exams` | 新增考试、读取自己的考试历史 |
| PUT / GET | `/api/v1/learning-goal` | 保存或读取院校、位次和各科目标 |
| GET | `/api/v1/learning/dashboard` | 差距、任务和目标达成指数聚合 |
| POST | `/api/v1/learning/plan` | 根据确定性算法生成七天计划 |
| PATCH | `/api/v1/study-tasks/{id}` | 完成、恢复或记录任务结果 |
| POST | `/api/v1/learning/review` | 保存本周目标复盘 |
| GET | `/api/v1/tutor/conversation` | 获取或创建自己的默认对话及历史 |
| POST | `/api/v1/tutor/chat` | 生成并持久化 Tutor 对话 |
| GET | `/api/v1/tutor/memory` | 查看记忆开关、滚动摘要和长期学习记忆 |
| PUT | `/api/v1/tutor/memory/settings` | 开启或关闭长期记忆 |
| DELETE | `/api/v1/tutor/memory/{id}` | 删除自己的一条学习记忆 |
| DELETE | `/api/v1/tutor/memory` | 清除自己的全部摘要和长期记忆 |

除 `/health` 外都必须携带 `Authorization: Bearer <token>`。服务端不接受客户端传入 user_id；Supabase 模式会调用 Auth 服务验证 Token，开发 Demo 只接受受限格式的 `demo:demo-*` Token。

## 数据库

- `profiles`：学生档案，一名 Auth 用户一条。
- `exam_records`：考试总分、排名和考试时间。
- `subject_scores`：归属于一场考试的学科成绩。
- `tutor_conversations`：用户的 Tutor 会话。
- `tutor_messages`：归属于会话的 user / assistant 消息。
- `learning_goals`：学习目标。
- `subject_targets`：目标下各学科的目标分和满分。
- `study_tasks`：每日学习任务。
- `weekly_reviews`：每周完成率、学习时间和目标达成指数快照。
- `memory_settings`：学生是否允许 Tutor 提取和读取长期记忆。
- `student_memories`：学习偏好、稳定难点、习惯、动机和学习约定。
- `conversation_summaries`：分批增量生成的对话滚动摘要。
- `app_users`：跨 APP、小程序的内部统一用户。
- `account_identities`：Supabase、微信等登录身份到内部用户的映射。
- `account_link_codes`：仅保存关联码哈希、目标账号、有效期和核销时间；不保存明文关联码。
- `entitlements`：会员等级、状态与每日 AI 次数上限。
- `ai_usage_daily`：按用户、日期记录 AI 调用次数和输入输出字符量。
- `admission_programs`：按省份、年份和院校专业组组织的招生目录；当前有全国31个内地省区市流程演示数据。
- `admission_articles`：升学资讯的频道、标题、摘要、发布日期和官方原文链接，不保存第三方文章正文。
- `admission_source_documents`：官方招生文件的页面、下载地址、SHA-256、抓取时间和有效行数。
- `admission_historical_results`：按官方文件与原始行号保存历年学校、专业或专业组、计划数、投档人数、投档分数、位次和同分排序项。
- `admission_score_line_sources`：保存批次线官方页面、SHA-256、页面大小、抓取时间和有效记录数。
- `admission_score_lines`：按省份、年份、类别和标准化线型保存官方批次线；当前为浙江普通类三类分数线。

RLS 通过 `auth.uid()` 限制顶层资源；`subject_scores` 和 `tutor_messages` 通过父表归属关系限制。FastAPI 使用 Service Role 时会再次按已验证的 user_id 检查资源归属。

## 质量检查

```bash
pnpm typecheck
pnpm lint
pnpm mini:build

cd services/api
pytest -q
```

测试覆盖 Demo Token、统一账号、服务端 AI 额度、微信配置保护、账号关联码过期与单次核销、跨端数据合并、旧微信会话重定向、全国31个内地省区市政策配置、十二个省级地区官方历史数据来源、浙江分段线哈希/表格/重复导入/事务回滚、广东投档人数、江苏同分排序、山东位次区间、北京同分科目、上海高分段原文、辽宁无投档标记、湖南空投档专业组和 Strict OOXML 兼容、广西官方 HTML 的 GBK 编码/表头/行数与空投档标记、江西 PDF/XLS 表头/连续序号/位次与范围提示、湖北 PDF 双层表头/页数/空投档标记、河北 XLSX 标题/表头/行数/空投档标记、多类志愿单位、院校专业组查询、冲稳保分层、档案保存、三次考试、目标设置、加权差距、七天计划、任务完成、周复盘、个性化 Mock 回复、结构化记忆、滚动摘要、记忆控制和跨用户隔离。

## 浙江官方数据导入

浙江试点使用 `services/api/data_sources/zhejiang.json` 固定六个官方页面和已审核文件哈希。原始 XLS 下载到已忽略的 `services/api/data/imports/zhejiang/`，不会把大文件提交进 Git；数据库保存来源、哈希和规范化结果。

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_zhejiang_admissions.py
```

导入器会重新访问浙江省教育考试院页面、发现真实附件、下载文件、核对 SHA-256 和七列表头，再以单文件事务替换数据。当前六份文件共有 74,997 条有效记录；空白尾行和脚注会被排除，官方“位次为空”的未满记录会保留。若官网附件或表头发生变化，任务会中止，必须人工复核后更新清单，防止静默导入错误数据。

## 广东官方数据导入

广东试点使用 `services/api/data_sources/guangdong.json` 固定 2024—2026 本科普通类历史、物理六份官方投档表及文件哈希。2024 官方 ZIP 和 2025—2026 官方 PDF 下载到已忽略的 `services/api/data/imports/guangdong/`；Git 只保存来源清单、导入器和数据库迁移。

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_guangdong_admissions.py
```

导入器会核对官方附件 SHA-256、过滤 PDF 中斜向“广东省教育考试院”水印、兼容每页重复表头和仅首页表头两种排版，再严格验证七列数据。当前六份文件共 15,868 条有效记录，保留院校代码、院校名称、历史/物理科类、专业组、计划数、投档人数、最低分和最低排位。任一附件哈希、表头、列数或关键字段变化都会停止整批事务，等待人工复核。

## 江苏官方数据导入

江苏试点使用 `services/api/data_sources/jiangsu.json` 固定 2024—2026 普通类本科批次历史、物理六份官方投档表及文件哈希。2024 为 XLS，2025—2026 为 PDF，原文件下载到已忽略的 `services/api/data/imports/jiangsu/`。

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_jiangsu_admissions.py
```

当前六份文件共 13,384 条有效记录。导入器核对 SHA-256、九列表头、四位院校代号、两位专业组和最低分，并过滤 PDF 斜向水印；同时保留语数、语数最高、外语、首选科目、再选科目最高成绩和志愿号六项同分排序指标。江苏官方本科投档表不直接发布最低位次，因此页面明确显示“官方未发布”，后端也不会错误地用学生位次过滤这些记录。

## 山东官方数据导入

山东使用 `services/api/data_sources/shandong.json` 固定山东省教育招生考试院 2024—2026 普通类常规批第1次志愿三份 XLS、附件地址、SHA-256、表头和有效行数：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_shandong_admissions.py
```

三年共 65,534 条有效记录。官方表以“专业（类）+院校”为单位并主要发布最低位次；2024—2025 保留投档计划数，2026 保留选考科目要求。对于“前50名”这类官方区间，数据库保留原文但不伪造精确位次，也不把它用于精确位次筛选。

## 北京官方数据导入

北京使用 `services/api/data_sources/beijing.json` 固定北京教育考试院 2024—2026 本科普通批官方表；2024 为官方 HTML 表，2025—2026 为 PDF：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_beijing_admissions.py
```

三年共 4,252 条有效记录。导入器保留院校、专业组、选科要求、投档总分、语文、数学、外语、三科选考和其他单科要求，并过滤PDF斜向水印。北京官方表不直接发布最低位次，因此后端不会错误套用位次过滤。

## 上海官方数据导入

上海使用 `services/api/data_sources/shanghai.json` 固定上海市教育考试院 2024—2026 本科普通批院校专业组三份 PDF：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_shanghai_admissions.py
```

三年共 4,301 条有效记录。导入器过滤斜向水印并保留七项同分指标。官方对580分及以上院校专业组不公布精确投档分，系统显示“580分及以上”原文，不将其改写成精确580分；上海官方表也不直接发布最低位次。

## 辽宁官方数据导入

辽宁使用 `services/api/data_sources/liaoning.json` 固定辽宁招生考试之窗 2024—2026 普通类本科批历史、物理六份官方附件：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_liaoning_admissions.py
```

三年共 43,820 条有效记录。2024 官方 ZIP、2025 只读加密 XLSX 和 2026 普通 XLSX 使用统一解析器，逐份核对 SHA-256、工作表、十二列表头和有效行数。系统保留专业投档最低分与七项同分排序数据；2024—2025 同分排序项全为0的310条记录按官方注释显示“无投档考生”，不会把控制线占位值误作真实投档线。辽宁官方表不直接发布最低位次，因此不执行历史位次过滤。

## 湖南官方数据导入

湖南使用 `services/api/data_sources/hunan.json` 固定湖南省教育考试院 2024—2026 普通高校招生本科批（普通类）第一次投档分数线三份官方附件：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_hunan_admissions.py
```

三年共 17,405 条院校专业组记录。导入器逐份核对 SHA-256、工作表、标题、表头和有效行数，在保持证书与主机名校验的前提下兼容官方附件站的旧 TLS 密码套件，并在内存中兼容2026官方 ZIP 内 Strict OOXML 工作簿。系统保留历史/物理科类、院校专业组、投档分、七项同分排序和备注；投档线为空的722条记录按官方说明显示“线上生源不足”。湖南官方表不直接发布最低位次，因此不执行历史位次过滤。

## 广西官方数据导入

广西使用 `services/api/data_sources/guangxi.json` 固定广西招生考试院 2024—2026 本科普通批首选历史、首选物理六个官方页面：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_guangxi_admissions.py
```

三年共 15,865 条院校专业组记录。导入器直接下载官方 GBK HTML 原文，逐页核对 SHA-256、页面标题、唯一数据表、五列表头和有效行数；原始页面保存在 Git 忽略目录。系统保留首选科目、院校代码、院校名称、专业组、投档最低分和备注；投档分为空时按官方说明显示“无出档考生”。广西官方表不直接发布最低位次，因此服务端忽略历史位次过滤。

## 江西官方数据导入

江西使用 `services/api/data_sources/jiangxi.json` 固定江西省教育考试院2024—2025本科投档情况统计表和2026本科缺额院校专业组首次投档表三份官方附件：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_jiangxi_admissions.py
```

三年当前共10,690条历史类、物理类院校专业组记录，其中2024年4,838条、2025年5,243条、2026年缺额院校范围609条；18条三校生类记录经完整序号核验后排除，不混入普通类查询。导入器逐页过滤PDF斜向水印，并核对SHA-256、PDF页数或XLS工作表、标题、表头、原始连续序号和有效行数。江西官方表直接提供投档分和最低投档排名，因此保留真实位次筛选；2026来源范围会在页面提示中明确标注为非完整本科批名单。

## 湖北官方数据导入

湖北使用 `services/api/data_sources/hubei.json` 固定省教育厅、省招办 2024—2026 本科普通批首选历史、首选物理六份投档表：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_hubei_admissions.py
```

三年共 14,297 条院校专业组记录。2024、2026 PDF 来自湖北省教育厅官方附件；2025 官方发布页以图片展示，导入器使用 HTTPS 完整 PDF 镜像并固定哈希，同时保留湖北招生考试网官方来源页供核验。导入器逐页校验文件哈希、页数、双层表头、院校专业组代码和有效行数，过滤官方斜向水印，并明确校验2026历史类末页为无表格附注页。系统保留首选科目、再选要求、投档分、七项同分排序和备注；空投档显示“无出档考生”。湖北官方表不直接发布最低位次，因此不执行历史位次过滤。

## 河北官方数据导入

河北使用 `services/api/data_sources/hebei.json` 固定河北省教育考试院 2024—2026 本科批历史科目组合、物理科目组合六份官方 XLSX：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_hebei_admissions.py
```

三年共 78,915 条院校专业记录。导入器逐份校验官方附件 SHA-256、唯一工作表、工作表尺寸、标题、科目组合、跨行表头、说明行、院校/专业代码和有效行数，原始附件只保存在 Git 忽略目录。系统保留投档最低分、七项同分排序和备注；空投档按官方说明显示“控制线上无合格生源”。河北官方表不直接发布最低位次，因此不执行历史位次过滤。

## 浙江官方分段线导入

V0.21 使用 `services/api/data_sources/zhejiang_score_lines.json` 固定浙江省教育考试院 2024—2026 各类别分数线页面、页面大小和 SHA-256，并只导入普通类第一段、第二段及特殊类型招生控制线：

```powershell
cd services/api
.\.venv\Scripts\python.exe scripts\import_zhejiang_score_lines.py
```

导入器会验证整页哈希、普通类表格列数、非空表头、两项分段线和特殊类型控制线，再在单个事务中替换全部年份。重复运行不会产生重复记录；任一页面或结构变化都会停止整批导入并回滚。APP 可直接打开官方原文，小程序继续采用复制官方链接的安全方式。

## V0.21 浙江官方分段线

- “批次线”从资讯入口升级为结构化工具，APP 和微信小程序共享 `/api/v1/admissions/score-lines` 与 contracts。
- 已核验的普通类数据为：2024 年一段 492、二段 269、特殊类型 595；2025 年 490、268、592；2026 年 494、266、594。
- 分段线与特殊类型招生控制线用途不同，页面明确提示它们不是具体院校或专业录取分数，也不是录取概率。
- 广东、江苏等其他省份仍保留官方资讯入口，未接入结构化批次线前不会展示虚构数字。

## V0.22 山东、北京、上海官方投档数据

- 新增9份2024—2026官方来源和三套严格导入器，合计74,087条记录；六个已接入真实历史投档数据的省级地区合计178,336条。
- 山东保留最低位次、投档计划数和2026选考要求；北京、上海保留投档分及官方同分科目。
- `min_score_text`、`min_rank_text` 专门保存“580分及以上”“前50名”等非精确官方原文，避免把区间伪装成精确值。
- APP 与微信小程序共享新字段；北京、上海、江苏因官方不直接发布最低位次，不执行历史位次过滤。

## V0.23 辽宁官方投档数据

- 新增辽宁2024—2026普通类本科批历史、物理六份官方来源，共43,820条；七个已接入真实历史投档数据的省级地区合计222,156条。
- 导入器兼容ZIP内XLSX、Office只读加密XLSX和普通XLSX，并锁定附件哈希、工作表、表头和行数。
- `min_score_text` 保存“无投档考生”，不把官方占位分数伪装成真实专业投档线。
- APP 与微信小程序均已开放辽宁历史数据查询；辽宁不发布最低位次，因此服务端忽略历史位次窗口参数。

## V0.24 湖南官方投档数据

- 新增湖南2024—2026普通高校招生本科批（普通类）第一次投档分数线三份官方来源，共17,405条；八个已接入真实历史投档数据的省级地区合计239,561条。
- 导入器固定官方附件哈希、工作表、标题、表头和行数，并兼容2026 ZIP内的Strict OOXML工作簿。
- `min_score_text` 保存“线上生源不足”，不会把空投档线伪装成0分；同分排序项和官方备注完整保留。
- APP 与微信小程序均已开放湖南历史数据查询；湖南不发布最低位次，因此服务端忽略历史位次窗口参数。

## V0.25 广西官方投档数据

- 新增广西2024—2026本科普通批首选历史、首选物理六个官方来源，共15,865条；九个已接入真实历史投档数据的省级地区合计255,426条。
- 导入器固定官方页面URL和SHA-256，严格验证GBK编码、页面标题、唯一数据表、五列表头、院校/专业组代码和有效行数。
- `min_score_text` 保存“无出档考生”，不会把空投档最低分伪装成0分；官方备注完整保留。
- APP 与微信小程序均已开放广西历史数据查询；广西不发布最低位次，因此服务端忽略历史位次窗口参数。

## V0.26 江西官方投档数据

- 新增江西省教育考试院三份官方来源，共10,690条历史类、物理类院校专业组记录；十个已接入真实历史投档数据的省级地区合计266,116条。
- 2024—2025为完整本科投档表；2026当前官方附件为本科缺额院校专业组首次投档表，系统通过批次名和数据说明明确限定范围。
- 导入器固定官方页面、附件与SHA-256，严格验证PDF页数或XLS工作表、表头、1起连续原始序号、院校/专业组代码和有效行数，并过滤斜向水印。
- APP 与微信小程序均已开放江西历史数据查询；官方最低投档排名原值保留，服务端按用户位次执行窗口筛选。

## V0.27 湖北官方投档数据

- 新增湖北2024—2026本科普通批首选历史、首选物理六份投档表，共14,297条；十一个已接入真实历史投档数据的省级地区合计280,413条。
- 导入器固定文件哈希、页数、逐页双层表头和有效行数，过滤水印，并对2026历史类末页附注进行显式校验。
- `min_score_text` 保存“无出档考生”，同分排序与官方备注完整保留；APP 与微信小程序均已开放湖北历史数据查询，服务端忽略湖北历史表的位次窗口参数。

## V0.28 河北官方投档数据

- 新增河北省教育考试院2024—2026本科批历史、物理科目组合六份官方 XLSX，共78,915条；十二个已接入真实历史投档数据的省级地区合计359,328条。
- 导入器固定官方发布页、附件和SHA-256，严格验证唯一工作表、尺寸、标题、科目组合、跨行表头、说明行、院校/专业代码和有效行数。
- `min_score_text` 保存“控制线上无合格生源”，不会把空投档最低分伪装成0分；七项同分排序与官方备注完整保留。
- APP 与微信小程序均已开放河北历史数据查询；官方不直接发布最低位次，服务端忽略河北历史表的位次窗口参数。

## 常见问题

### App 提示“无法连接 AI 服务”

确认 FastAPI 的 `/health` 可访问，并检查 `EXPO_PUBLIC_API_URL`。真机不能使用 `127.0.0.1` 指向电脑；请使用电脑局域网 IP，并允许 8000 端口通过本机防火墙。

### 注册后没有自动登录

Supabase 项目若启用了邮箱确认，用户需要先点击邮件验证链接，再回到登录页登录。这是预期行为。

### 修改 `.env` 后没有生效

停止 Expo，再运行 `pnpm --dir apps/mobile start --clear`。FastAPI 也需要重启。

### 没有 OpenAI Key 是否能运行？

能。保持 `AI_PROVIDER=mock`；健康检查会显示 `MockProvider`。

### 为什么 Demo 登录不校验真实密码？

Demo Auth 只用于无 Supabase 凭据时跑通本地闭环，不是生产认证。配置有效的 Supabase URL 和 Publishable Key 后，客户端会自动切换到真实 Auth。

## V0.3 学习记忆与成本控制

- 原始聊天完整保存供学生查看，但每次 Tutor 请求最多注入最近 8 条消息。
- Tutor 最多检索 5 条与当前问题相关的长期记忆，单条内容限制 300 字。
- “请记住”“我更喜欢”“我通常”等高信号表达优先由确定性规则提取，不消耗模型 Token。
- 每累计 12 条新消息才调用一次模型，增量更新不超过 500 汉字的滚动摘要；不会反复总结全部历史。
- 学生可以在 Tutor 的“记忆”入口查看、逐条删除、全部清除或关闭长期记忆。
- 真实 OpenAI Provider 的记忆整理使用 Responses API Structured Outputs，普通 Tutor 回答仍限制为最多 800 输出 Token。

## V0.5 浙江志愿试点

- 浙江规则作为独立 `ProvinceAdmissionPolicy` 接入：普通类以“1所院校的1个专业（类）”为志愿单位，最多 80 个，先检查选考科目，再使用位次作为候选定位依据。
- APP 首页和账号页均有“浙江志愿试点”入口；微信小程序底部新增“志愿”Tab。
- 推荐算法是服务端确定性规则，不调用大模型、不额外消耗 Token，也不展示伪精确录取概率。
- 当前内置 9 条虚构院校专业数据，名称均带“（演示）”，API 和页面持续显示“非真实录取数据”警告，只用于验证产品流程。
- 新增其他省份时，在 `PROVINCE_POLICIES` 注册省级策略，并按统一 `admission_programs` 结构导入该省年度数据；APP 和小程序页面无需重写推荐算法。
- 浙江规则来源：[浙江省教育考试院 2026 年志愿填报百问百答](https://www.zjzs.net/art/2026/6/17/art_159_12390.html)。真实上线还必须逐条核对当年招生计划、招生章程、体检、语种、单科成绩等限制。

## V0.6 升学信息中心融合

- 保留原有“考试成绩 → 目标差距 → 七天任务 → AI Tutor → 每周复盘”主闭环；升学信息中心是新增的“升学”层，不替代学习首页和 Tutor。
- APP 与微信小程序的浙江升学页均提供查大学、查专业、查就业、提前批、位次查询、批次线、选科助手、专业定位、强基计划和军警校十个入口。
- 位次查询、选科助手、查大学和查专业已接到现有浙江候选池；提前批、批次线、强基计划和军警校先接官方资讯；就业和专业定位在没有可靠数据或测评模型前明确显示“建设中”。
- 资讯频道按大事件、热门、浙江、志愿填报、军警校、强基计划、综合评价、专项计划、三大招飞、选科、高职提前、竞赛和家庭教育组织。
- 首批内容只保存官方标题、海冬青撰写的短摘要和原文链接，来源为浙江省教育考试院、教育部和阳光高考；不复制竞品内容和文章正文。
- APP 可直接打开官方原文；小程序因第三方网页业务域名限制，点击资讯会复制官方链接，避免绕过微信安全规则。
- 新增省份时复用同一个 Hub、频道与工具契约，仅增加省级策略、年度目录和省级官方内容，不重写双端页面。

## V0.7 广东、江苏扩展

- 省级策略注册表现包含 `ZJ`、`GD`、`JS`，APP 和微信小程序在同一升学页直接切换，不复制页面或接口。
- 广东普通类以院校专业组为志愿单位，演示配置按 45 个院校专业组展示；物理、历史分列，并校验“首选科目二选一＋再选科目四选二”。
- 江苏普通类本科以院校专业组为志愿单位，演示配置按 40 个院校专业组展示；投档按物理、历史科目类分列，同样执行 3+1+2 组合校验。
- `admission_programs` 新增 `choice_group_code`，广东和江苏结果卡会展示专业组编号；浙江仍按“院校＋专业（类）”直接志愿单位处理。
- 两省各内置 6 条名称带“（演示）”的虚构专业数据，用于冲稳保流程演示；广东和江苏历史投档查询已分别在 V0.19、V0.20 接入真实官方数据，但年度招生计划与真实志愿推荐仍未接入。
- 广东资讯接入省教育考试院高考综合改革与平行志愿规则，江苏接入 2026 志愿填报热点问题、第二阶段通告和考后提醒。

## V0.8 山东、山西、河南、河北扩展

- 省级策略注册表扩展为 `ZJ / GD / JS / SD / SX / HA / HB`；APP 与微信小程序从后端动态获取省份，不复制页面。
- 山东采用“3+3”选科和最多 96 个“专业（专业类）+学校”志愿；河北采用“3+1+2”和最多 96 个“专业（类）+学校”志愿。
- 山西普通本科批配置为 45 个院校专业组，河南普通本科批配置为 48 个院校专业组；两省均执行“首选科目二选一＋再选科目四选二”。
- 四省各内置 6 条带“（演示）”的虚构专业数据，并新增省级官方规则/资讯入口；分数、位次和院校名称均不得用于真实填报。
- 七个省份按钮在 APP 和小程序自动换行，学生档案中的广东、江苏、山东、山西、河南、河北可自动映射到对应升学中心。

## V0.9 北京、上海、天津扩展

- 注册表新增 `BJ / SH / TJ`，三地均使用 3+3 选科校验和院校专业组模式；APP 与小程序继续动态渲染，不复制页面。
- 北京本科普通批配置 30 个院校专业组、组内一般 6 个专业；上海本科普通批配置 24 个院校专业组、组内最多 4 个专业；天津普通本科A阶段配置 50 个院校专业组、组内 6 个专业。
- 三地各内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、院校名称均不得用于真实报考。
- 学生档案中的北京、上海、天津会自动映射到对应升学中心；十个省市按钮继续使用四列自动换行布局。

## V0.10 安徽、福建、湖北、湖南扩展

- 注册表新增 `AH / FJ / HU / HN`，四省均复用 3+1+2 选科校验和院校专业组模式，双端继续从后端动态渲染。
- 安徽普通本科批配置 45 个院校专业组，福建普通类本科批配置 50 个，湖北本科普通批和湖南本科批各配置 45 个。
- 四省各内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、招生计划及院校名称均不得用于真实报考。
- 学生档案中的安徽、福建、湖北、湖南会自动映射到对应升学中心；十四省市入口继续使用四列自动换行布局。

## V0.11 江西、辽宁扩展

- 注册表新增 `JX / LN`，两省均执行 3+1+2 选科校验，APP 与小程序继续从后端动态渲染。
- 江西本科批配置 45 个院校专业组，每组 6 个专业并可选择服从调剂；辽宁本科批配置 112 个“专业+学校”平行志愿。
- 两省各内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、招生计划及院校名称均不得用于真实报考。
- 学生档案中的江西、辽宁会自动映射到对应升学中心；十六省市入口继续使用四列自动换行布局。

## V0.12 四川、陕西扩展

- 注册表新增 `SC / SN`，两省均复用 3+1+2 选科校验和院校专业组模式，双端继续从后端动态渲染。
- 四川普通类本科批次B段和陕西本科批均配置 45 个院校专业组，每组最多 6 个专业并可选择组内调剂。
- 两省各内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、招生计划及院校名称均不得用于真实报考。
- 学生档案中的四川、陕西会自动映射到对应升学中心；十八省市入口继续使用四列自动换行布局。

## V0.13 吉林扩展

- 注册表新增 `JL`，复用 3+1+2 选科校验和院校专业组模式，双端继续从后端动态渲染。
- 吉林普通类本科批配置 50 个院校专业组，每组 6 个专业并可选择服从调剂。
- 内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、招生计划及院校名称均不得用于真实报考。
- 学生档案中的吉林会自动映射到对应升学中心；十九省市入口继续使用四列自动换行布局。

## V0.14 黑龙江、云南、贵州扩展

- 注册表新增 `HL / YN / GZ`，三省均复用 3+1+2 选科校验，双端继续从后端动态渲染。
- 黑龙江普通本科批配置 45 个院校专业组，每组 6 个专业；云南本科批配置 40 个院校专业组，每组 10 个专业；贵州本科批配置 96 个“专业（类）+院校”平行志愿。
- 三省各内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、招生计划及院校名称均不得用于真实报考。
- 学生档案中的黑龙江、云南、贵州会自动映射到对应升学中心；二十二省市入口继续使用四列自动换行布局。

## V0.15 广西、重庆扩展

- 注册表新增 `GX / CQ`，两地均复用 3+1+2 选科校验；同时完善自治区名称缩写，为后续自治区扩展保留统一路径。
- 广西本科普通批配置 40 个院校专业组，每组 20 个专业并可选择组内调剂；重庆本科批配置 96 个“专业（类）+学校”平行志愿。
- 两地各内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、招生计划及院校名称均不得用于真实报考。
- 学生档案中的广西、重庆会自动映射到对应升学中心；二十四省市入口继续使用四列自动换行布局。

## V0.16 海南、甘肃、青海、宁夏扩展

- 注册表新增 `HI / GS / QH / NX`；海南复用 3+3 校验，甘肃、青海、宁夏复用 3+1+2 校验，双端继续动态渲染。
- 海南本科普通批配置 30 个院校专业组，甘肃本科批配置 45 个院校专业组，青海本科批配置 96 个“专业（类）+院校”平行志愿，宁夏本科批B段配置 45 个院校专业组。
- 四地各内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、招生计划及院校名称均不得用于真实报考。
- 学生档案中的海南、甘肃、青海、宁夏会自动映射到对应升学中心；二十八省区市入口继续使用四列自动换行布局。

## V0.17 西藏、内蒙古、新疆与全国覆盖

- 注册表新增 `XZ / NM / XJ`，全国31个内地省区市均已具备独立服务端策略和双端入口。
- 西藏继续使用“3+文综/理综”，平行志愿批次配置 10 个院校志愿、每校 4 个专业；新疆继续使用传统文理科，本科一、二批配置 18 个院校志愿、每校 6 个专业。
- 内蒙古按 3+1+2 校验，本科批配置 60 个院校专业组，每组 12 个专业并可选择服从调剂。
- 西藏和新疆在双端自动显示“科类（文科/理科）”，不错误要求三门选考科目；内蒙古继续显示三门选考科目。
- 三地各内置 6 条名称带“（演示）”的虚构专业数据和 2 条官方资讯入口；分数、位次、招生计划及院校名称均不得用于真实报考。

## V0.28 双端边界与已知限制

- 目标达成指数只衡量成绩接近度、任务完成率和学习连续性，不是录取概率。
- 七天计划采用确定性差距权重分配，任务内容仍是初级模板，尚未细化到知识点。
- 每个学生默认使用一个 Tutor 会话，数据结构已允许扩展多个会话。
- APP 与微信小程序的账号关联和冲突合并已完成：APP 生成十分钟有效的一次性关联码，小程序核销后保留 APP 为主账号，并迁移微信端考试、任务、聊天、记忆、身份、会员和用量数据。
- 合并冲突规则为“APP 已有档案与学习目标优先、空字段由小程序补齐、会员取更高等级、AI 用量累加、重复长期记忆去重”；旧微信会话会自动解析到合并后的主账号。
- 正式环境仍需部署全部 23 个 Supabase Migration，并配置微信 AppID、AppSecret、HTTPS API 域名后进行真机联调。
- 小程序首版已有微信登录、学生建档、今日任务概览、目标指数、AI 剩余额度和 Tutor 对话；考试录入、目标编辑、记忆管理等完整页面仍在 Expo App 中。
- 未实现流式输出、离线发送队列、手机号/Apple 登录。
- 尚未接入生产监控、崩溃报告和 E2E 真机自动化。
- 学生档案中的省份与选科仍为自由输入；升学中心已提供全国31个内地省区市受控切换，并在生成候选池时校验对应地区的 3+3、3+1+2 或文理科组合。
- 已实现会员等级、每日回复次数硬限制和字符量台账；真实模型返回的精确 Token 数与人民币成本核算仍需在 Provider 层接入。

## V0.28 后续建议

1. 分地区建设全国31个内地省区市真实招生计划、招生章程与历年位次的授权/官方数据管线，并加入版本、校验和回滚流程。
2. 将任务细化到知识点，并允许学生调整、补充和记录结果。
3. 增加成绩趋势图、目标调整历史和更完整的周复盘页。
4. 增加 Tutor 流式输出、会员额度和每用户 Token 成本看板。
5. 在具备真实招生数据后再实现冲稳保，不展示伪精确录取概率。

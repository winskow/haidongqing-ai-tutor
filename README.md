# 海冬青 AI Tutor

面向中国高中生的升学目标驱动型 AI 学习产品。V0.3 已形成可运行闭环：欢迎页 → 注册/登录 → 学生档案 → 录入考试 → 设置院校与各科目标 → 差距分析 → 七天学习计划 → 完成任务 → 周复盘 → 带长期学习记忆的 AI Tutor 对话。

当前工程默认无需任何云端密钥即可运行：移动端进入 Demo Auth，FastAPI 使用 SQLite 和 `MockProvider`。配置 Supabase 后会自动切换为真实邮箱认证、PostgreSQL、Auth 与 RLS；AI 请求始终经过 FastAPI。

## 目录结构

```text
.
├─ apps/mobile/                 Expo + React Native + TypeScript + Expo Router
│  ├─ app/                     页面与路由
│  └─ src/                     组件、认证上下文、API、主题、类型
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

也可以在 Supabase SQL Editor 中按文件名顺序执行 `supabase/migrations` 下的三个 SQL 文件。V0.3 Migration 会额外创建记忆设置、结构化学习记忆和滚动摘要表，并为它们启用 RLS。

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

RLS 通过 `auth.uid()` 限制顶层资源；`subject_scores` 和 `tutor_messages` 通过父表归属关系限制。FastAPI 使用 Service Role 时会再次按已验证的 user_id 检查资源归属。

## 质量检查

```bash
pnpm --dir apps/mobile typecheck
pnpm --dir apps/mobile lint

cd services/api
pytest -q
```

测试覆盖 Demo Token、档案保存、三次考试、目标设置、加权差距、七天计划、任务完成、周复盘、个性化 Mock 回复、结构化记忆、滚动摘要、记忆开关/删除和跨用户隔离。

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

## V0.3 边界与已知限制

- 目标达成指数只衡量成绩接近度、任务完成率和学习连续性，不是录取概率。
- 七天计划采用确定性差距权重分配，任务内容仍是初级模板，尚未细化到知识点。
- 每个学生默认使用一个 Tutor 会话，数据结构已允许扩展多个会话。
- 未实现流式输出、离线发送队列、手机号/微信/Apple 登录。
- 尚未接入生产监控、崩溃报告和 E2E 真机自动化。
- 省份与选科暂用自由输入，后续应使用受控选项并考虑各省差异。
- 尚未实现会员等级、每日回复额度和按用户 Token 成本台账；当前先通过上下文裁剪、批量摘要和输出上限控制成本。

## V0.4 建议（本阶段不实现）

1. 增加各省选科规则、院校专业和历年位次的权威数据管线。
2. 将任务细化到知识点，并允许学生调整、补充和记录结果。
3. 增加成绩趋势图、目标调整历史和更完整的周复盘页。
4. 增加 Tutor 流式输出、会员额度和每用户 Token 成本看板。
5. 在具备真实招生数据后再实现冲稳保，不展示伪精确录取概率。

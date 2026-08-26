# V0.4 APP + 微信小程序架构与安全边界

```text
Expo App ── Supabase Auth ──┐
                            ├─ Bearer Token → 统一内部 user_id
微信小程序 ── wx.login ─────┘
          ↓
FastAPI /api/v1
  ├─ 验证 Supabase Token / 微信 code，并解析 account_identities
  ├─ Entitlement：会员等级、每日 AI 次数硬限制、用量台账
  ├─ Repository：Supabase 或本地 SQLite
  ├─ TutorService：档案 + 最近8条消息 + 摘要 + 相关记忆 → Tutor Context
  ├─ MemoryService：零成本显式提取 + 每12条消息增量整理
  ├─ LearningService：最近三次考试 → 学科差距 → 七天任务 → 目标达成指数
  └─ AIProvider：Mock 或 OpenAI
          ↓
Supabase PostgreSQL（RLS） / SQLite（仅开发）
  └─ app_users → account_identities → 全部业务数据
```

V0.2 的计算边界：

- 最近三次学科得分率按 `50% / 30% / 20%` 加权，只有一到两次考试时会重新归一化权重。
- 学科目标和当前水平统一换算为百分比，避免不同满分直接比较。
- 七天计划按照差距权重分配每日时间，每个进入计划的学科保留最少 15 分钟。
- 目标达成指数由成绩接近度 50%、任务完成率 30%、学习连续性 20% 组成。
- 上述指标用于学习执行反馈，不表示录取概率；AI 不参与数值计算。

V0.3 的记忆边界：

- `tutor_messages` 保存完整原始聊天，但不会在每次请求中全部发送给模型。
- `conversation_summaries` 只保存不超过 1200 字的滚动摘要和已处理消息游标。
- `student_memories` 只保存学习偏好、稳定难点、习惯、动机与明确约定，Tutor 每次最多检索 5 条。
- 学生关闭记忆时，Tutor 不读取记忆，也不提取新记忆；重新开启时从当前消息位置继续。
- 删除记忆会清空原内容并保留不可见指纹墓碑，避免旧聊天在后台整理时自动恢复已删除内容。
- 清除全部记忆会同时清除滚动摘要并把处理游标推进到当前历史末尾，原始聊天仍按聊天历史功能保留。

安全边界：

- 移动端仅持有 Supabase Publishable Key，不持有 Service Role 或 AI Key。
- FastAPI 不读取请求体中的 user_id；身份只来自已验证 Token。
- Supabase 所有业务表均启用 RLS，子资源通过父资源所有权判断。
- Repository 的会话读写方法必须同时接收 user_id 和 conversation_id，防止仅凭可猜测资源 ID 越权。
- `ALLOW_DEMO_AUTH` 只在 `APP_ENV=development` 时生效。
- 微信 AppSecret 与 `SESSION_SIGNING_KEY` 只存在于 FastAPI；小程序只持有服务端签发的限时 HMAC 会话。
- APP 和小程序不能提交 user_id；所有业务表只接受认证层解析得到的内部统一 user_id。
- Tutor 调用前由服务端读取 `entitlements` 和当天用量，客户端修改界面数字不能绕过额度。
- 摘要和记忆属于未成年人学习数据；生产环境必须加密传输、限制后台访问并提供删除能力。
- 生产应设置 `APP_ENV=production`、`ALLOW_DEMO_AUTH=false`，并通过秘密管理服务注入 Service Role 与模型 Key。

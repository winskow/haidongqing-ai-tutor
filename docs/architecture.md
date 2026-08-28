# V0.11 APP + 微信小程序 + 十六省市升学信息中心架构与安全边界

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
  ├─ AdmissionsService：省级规则 → 选科校验 → 位次分层 → 冲稳保候选池
  │    └─ ProvinceAdmissionPolicy Registry：ZJ / GD / JS / SD / SX / HA / HB / BJ / SH / TJ / AH / FJ / HU / HN / JX / LN
  ├─ AdmissionsHub：工具能力注册表 + 分类资讯摘要 + 官方原文来源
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

V0.5 的志愿边界：

- `admission_programs` 使用 `province_code + admission_year` 分区语义，省级数据与省级规则解耦。
- 省份策略只负责志愿单位、选考匹配和位次分层阈值；Repository 负责 SQLite/Supabase 数据读取。
- 浙江试点按官方规则采用“院校＋专业（类）”志愿单位、选科前置校验和位次定位，但内置目录为虚构演示数据。
- 推荐结果只分“冲、稳、保”候选区间，不生成录取概率；AI Tutor 不参与数值计算。
- 每条目录数据必须携带 `data_status`、`source_label`、`source_url` 和年份；过期数据必须可禁用。
- 新增省份时新增 ProvinceAdmissionPolicy 并导入同结构年度目录，不在客户端复制省级业务规则。

V0.7 的三省扩展边界：

- 浙江使用“院校＋专业（类）”直接志愿单位；广东和江苏使用院校专业组，统一目录以可空 `choice_group_code` 兼容两种模式。
- 广东、江苏的 `ThreePlusOnePlusTwoAdmissionPolicy` 要求物理/历史二选一，并从化学、生物、政治、地理中选择两门。
- APP 和微信小程序只传 `province_code`、位次和选科；省级志愿数量、志愿单位、频道和匹配规则全部由 FastAPI 返回。
- 当前两省目录为虚构演示数据，位次分层阈值只用于验证产品闭环，不得用于真实填报。

V0.8 的七省扩展边界：

- 山东继续使用 3+3 选科并采用“专业（专业类）+学校”单位；河北使用 3+1+2 并采用“专业（类）+学校”单位，两省均配置 96 个普通类本科志愿。
- 山西、河南复用 `ThreePlusOnePlusTwoAdmissionPolicy`，分别配置 45、48 个院校专业组；专业组编号只用于组模式省份。
- APP 和小程序从同一省级注册表动态渲染七省入口，省份增长不新增客户端业务分支；多省按钮采用自动换行布局。
- 四个新增省份的院校、分数与位次均为虚构演示数据；官方来源只用于核验志愿结构和选科规则。

V0.9 的十省市扩展边界：

- 北京、上海、天津复用 3+3 校验并采用院校专业组志愿单位，但分别配置 30、24、50 个普通本科志愿。
- 三地组内专业数量不同：北京一般 6 个、上海最多 4 个、天津 6 个；差异保存在服务端 `choice_unit`，双端不硬编码。
- APP 和小程序根据注册表动态渲染十省市入口，并从学生档案自动识别京沪津。
- 三地院校、分数和位次均为虚构演示数据；官方来源只用于核验志愿结构、选科和投档规则。

V0.10 的十四省市扩展边界：

- 安徽、福建、湖北、湖南复用 `ThreePlusOnePlusTwoAdmissionPolicy`，分别配置 45、50、45、45 个院校专业组。
- 四省差异只保存在服务端策略和年度数据中；APP 与小程序根据注册表动态增加入口，并从学生档案自动识别皖闽鄂湘。
- 四省院校、分数和位次均为虚构演示数据；官方来源只用于核验志愿结构、选科和投档规则。

V0.11 的十六省市扩展边界：

- 江西复用院校专业组模式并配置 45 个志愿；辽宁复用“专业+学校”直接志愿单位并配置 112 个志愿，两省均执行 3+1+2 校验。
- 两省差异只保存在服务端策略和年度数据中；APP 与小程序根据注册表动态增加入口，并从学生档案自动识别赣辽。
- 两省院校、分数和位次均为虚构演示数据；官方来源只用于核验志愿结构、选科和投档规则。

V0.6 的内容边界：

- 工具能力由后端注册为 `active`、`official_reference` 或 `planned`，客户端不把未完成能力伪装成可用功能。
- `admission_articles` 只保存标题、短摘要、分类、发布时间和来源链接，不存储第三方正文。
- 省级内容使用 `province_code` 隔离；全国政策使用空省份并可被所有省级 Hub 复用。
- 资讯按 `data_status` 控制有效性，过期内容不出现在 Feed；正式运营需要审核、校验和撤回流程。
- 小程序不代理或镜像不在业务域名白名单内的第三方网页，当前通过复制官方链接交付原文入口。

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

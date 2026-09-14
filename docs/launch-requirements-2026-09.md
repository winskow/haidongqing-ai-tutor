# 海冬青升学 AI 上线合规与平台要求（2026-09）

> 核验日期：2026-09-09
> 适用范围：iOS App、Android App、微信小程序；面向中国高中生，包含账号、成绩/位次、学习计划和生成式 AI 对话。
> 来源原则：仅引用 Apple、Google、微信及中国政府部门的官方一手资料。本文是工程与提审清单，不替代律师、主管部门或平台审核意见。

## 结论先行

如果计划在未来几天内提交审核，以下事项应视为发布阻断项：

| 优先级 | 阻断项 | 上线前动作 |
| --- | --- | --- |
| P0 | 中国大陆 APP/小程序备案 | 确认运营主体、域名和接入商，取得 APP/小程序备案号；教育类互联网信息服务备案还可能要求主管部门审核同意文件。新业务应先备案再开展，省级通信管理局材料齐全后法定办理时限为 20 个工作日，因此若尚未申请，“几天内中国大陆正式上线”存在客观时间风险。[工信部通知，2023-08-04](https://www.miit.gov.cn/zwgk/zcwj/wjfb/tz/art/2023/art_920db564162e4312916a01bed6540ad8.html)、[工信部解读](https://www.miit.gov.cn/jgsj/xgj/hlwgl/art/2023/art_564bf0759d7e41d5b4aa8ce4996b9e84.html) |
| P0 | 中国大陆生成式 AI 备案/登记路线 | 如果面向境内公众提供 AI 对话，应优先选择已备案的境内模型服务；直接调用已备案模型 API 的应用或功能，由属地网信部门开展登记。上线后在显著位置或产品详情页展示模型名称、备案号或上线编号。[国家网信办公告，2026-01-09](https://www.cac.gov.cn/2026-01/09/c_1769688009588554.htm) |
| P0 | AI 标识、过滤和举报 | AI 回答应有显式“AI 生成”提示；可复制、下载、导出的生成内容也要按适用标准保留标识。每条回答旁提供 App 内举报入口，后端建立审核、处置和反馈流程。中国标识规则已于 2025-09-01 生效；Google 对生成式 AI 的 App 内举报是明确要求，Apple 对 chatbot 也要求过滤、举报和及时响应。[国家网信办标识办法答问](https://www.cac.gov.cn/2025-03/14/c_1743654685896173.htm)、[Google AI 内容政策](https://support.google.com/googleplay/android-developer/answer/13985936?hl=en)、[Apple Guidelines 4.7.1](https://developer.apple.com/app-store/review/guidelines/) |
| P0 | 未成年人和不满 14 周岁用户 | 不满 14 周岁用户的全部个人信息均属于敏感个人信息；必须取得父母或其他监护人同意，并制定专门规则。不能只用一个无法验证身份的“我是监护人”勾选框作为最终方案；至少要有年龄分流、监护人授权记录、撤回/删除通道和最少必要处理。[个人信息保护法第 28、31 条](https://www.cac.gov.cn/2021-08/20/c_1631050028355286.htm)、[儿童个人信息网络保护规定](https://www.cac.gov.cn/2019-08/23/c_1124913903.htm) |
| P0 | 真实隐私政策和主体信息 | 在公开、稳定、无需登录的 HTTPS 网页发布隐私政策，写明真实运营主体、联系方式、数据类型、用途、第三方、保存期限、删除和撤回方式；App 内和两家商店均可访问。不能保留“待配置”占位内容。[Apple 5.1.1](https://developer.apple.com/app-store/review/guidelines/)、[Google User Data](https://support.google.com/googleplay/android-developer/answer/10144311?hl=en) |
| P0 | 账号删除双入口 | App 内保留永久注销；另建公开 HTTPS 账号删除网页。Google 要求 App 内和网页两条入口，Apple 至少要求 App 内可发起。删除必须覆盖关联数据而不是冻结账号。[Apple 账号删除](https://developer.apple.com/support/offering-account-deletion-in-your-app/)、[Google 账号删除](https://support.google.com/googleplay/android-developer/answer/13327111?hl=en) |
| P0 | iOS 第三方 AI 数据同意 | 向第三方 AI 发送任何个人数据前，明确说明发送给谁/哪类服务、发送什么、用途和保存方式，并取得显式许可；未同意时仍应提供非 AI 基础功能。[Apple Guidelines 5.1.2(i)，页面于 2026-06-08 更新](https://developer.apple.com/app-store/review/guidelines/) |
| P0 | 构建版本 | iOS 自 2026-04-28 起须使用 Xcode 26+ 和 iOS 26 SDK 构建；Google Play 自 2026-08-31 起手机/平板新 App 和更新须以 Android 16 / API 36+ 为目标。[Apple Upcoming Requirements](https://developer.apple.com/news/upcoming-requirements/)、[Google Target API](https://support.google.com/googleplay/android-developer/answer/11926878?hl=en) |

## Apple App Store

### 隐私与第三方 AI

- 所有 App 都要在 App Store Connect 填写隐私政策 URL，并在 App 内提供容易访问的入口。政策要说明收集的数据、收集方式、用途、第三方保护、保存/删除以及撤回同意的方法。[Apple Guidelines 5.1.1](https://developer.apple.com/app-store/review/guidelines/)
- App Privacy（Privacy Nutrition Label）要覆盖开发者自身和所有第三方 SDK/服务的数据行为，并持续保持准确。对本项目至少逐项核对账号标识、学生档案、考试成绩、位次、学习目标、任务、AI 输入/对话、使用数据、诊断数据，以及 AI/云服务是否接收这些数据。[Apple App Privacy](https://developer.apple.com/help/app-store-connect/manage-app-information/manage-app-privacy/)
- Apple 现行 5.1.2(i) 明确把“第三方 AI”列入数据共享披露范围：共享个人数据前必须明确告知数据将在何处、如何使用，并取得显式许可。[Apple Guidelines 5.1.2](https://developer.apple.com/app-store/review/guidelines/)
- 若使用 Apple 列出的常见第三方 SDK，提交包还应核对第三方 SDK 签名、Privacy Manifest 和 Required Reason API 声明。[Apple Privacy Manifest](https://developer.apple.com/documentation/bundleresources/adding-a-privacy-manifest-to-your-app-or-third-party-sdk)

可执行验收：

1. 首次打开 AI Tutor 前展示单独的数据共享说明；记录同意版本、时间、用户和撤回状态。
2. 不把姓名、手机号、邮箱、精确学校等无关身份字段拼入模型提示词。
3. App Store Connect 隐私答案必须与实际网络请求、Supabase、AI 服务及 SDK 完全一致。

### 账号、登录与审核访问

- 自 2022-06-30 起，凡支持账号创建的 App，必须让用户在 App 内发起完整账号删除；临时停用不算删除。[Apple 账号删除](https://developer.apple.com/support/offering-account-deletion-in-your-app/)
- 若 iOS 主账号采用微信、Google、Facebook 等第三方/社交登录，必须同时提供满足最少收集、隐藏邮箱和无未同意广告跟踪的等价登录；Sign in with Apple 是标准实现。仅使用自有邮箱密码体系时不因 4.8 被强制增加 Apple 登录。[Apple Guidelines 4.8](https://developer.apple.com/app-store/review/guidelines/)
- 登录型 App 要向 App Review 提供长期有效的审核账号或完整演示模式，审核期间后端和 AI 服务必须在线；占位内容、失效链接或崩溃会导致拒绝。[Apple Review 准备要求](https://developer.apple.com/app-store/review/guidelines/)

### AI、年龄与未成年人

- Apple 4.7 明确覆盖 chatbot；相关软件必须有不良内容过滤、内容举报、及时响应和阻止滥用者的能力。[Apple Guidelines 4.7.1](https://developer.apple.com/app-store/review/guidelines/)
- 应如实完成年龄评级问卷，把 AI 助手可能产生的内容纳入评级。不要把高中升学产品勾选为 Kids Category，除非确定长期遵守 Kids 全套规则；Kids Category 一般不得向第三方发送可识别的儿童/设备信息，也不应接入普通第三方分析和广告 SDK。[Apple 年龄评级更新](https://developer.apple.com/news/?id=ks775ehf)、[Apple Kids Category 规则](https://developer.apple.com/app-store/review/guidelines/)
- 如计划在中国大陆 App Store 发布，应在 App Store Connect 提交与工信部备案信息一致的 ICP/APP 备案号；缺失或不一致会导致中国大陆不可用。[Apple 中国大陆供应要求](https://developer.apple.com/help/app-store-connect/reference/app-information/app-information)、[状态说明](https://developer.apple.com/cn/help/app-store-connect/reference/app-information/app-and-submission-statuses)

## Google Play

### Data safety、隐私政策与账号删除

- 每个 App 都要完成准确的 Data safety 表单，覆盖 App 和全部 SDK 的收集、共享、用途、传输加密和删除情况，并与隐私政策一致。[Google Data safety](https://support.google.com/googleplay/android-developer/answer/10787469?hl=en)
- 隐私政策即使 App 不收集敏感数据也必须提供；要同时出现在 Play Console 和 App 内。URL 必须公开、有效、非地域限制、不是 PDF，并写明 App/开发者名称、隐私联系人、数据处理、第三方、保护、保留和删除。[Google User Data](https://support.google.com/googleplay/android-developer/answer/10144311?hl=en)
- 支持账号创建时，必须同时有 App 内删除入口和无需重新安装 App 即可使用的公开网页入口；注销时删除关联数据，合法保留项要说明原因和期限。[Google 账号删除](https://support.google.com/googleplay/android-developer/answer/13327111?hl=en)

建议单独上线两个稳定页面：

```text
https://<正式域名>/privacy
https://<正式域名>/account-deletion
```

删除页需明确写“海冬青升学 AI”，提供可实际完成的删除/申请路径，并说明处理时限和例外保留数据。

### 生成式 AI

- 文本聊天机器人属于 Google AI-Generated Content 政策范围。开发者必须阻止受限制内容，尤其是儿童剥削/虐待、危险行为、自残、欺凌骚扰、欺骗和恶意代码。[Google AI 政策说明](https://support.google.com/googleplay/android-developer/answer/14094294?hl=en)
- App 内必须提供无需退出 App 的举报/标记功能，且举报必须真正进入过滤和审核流程。[Google AI-Generated Content](https://support.google.com/googleplay/android-developer/answer/13985936?hl=en)
- Google 在 2026-07-15 的政策公告中再次澄清：User Data 政策同样适用于向第三方 AI 共享数据，开发者仍对披露、同意和有限使用负责。[Google 2026-07-15 公告](https://support.google.com/googleplay/android-developer/answer/17134731?hl=en)

最低举报闭环：

```text
AI 回答旁“举报”
→ 错误信息 / 不适内容 / 危险建议 / 侵犯隐私 / 其他
→ 后端保存会话、回答、模型、规则命中、举报原因和时间
→ 运营后台待处理队列
→ 处置状态与必要的用户反馈
```

### 目标受众与 Families

- 发布前必须准确选择目标年龄段；13–15 和 16–17 在部分地区仍可能属于儿童。高中升学产品应按真实受众选择，不能为了规避政策虚报 18+。[Google 目标受众设置](https://support.google.com/googleplay/android-developer/answer/9867159?hl=en)
- 只要目标受众包含儿童，就要遵守 Families：披露儿童数据，使用适合儿童的 API/SDK；儿童或未知年龄用户不得传输 AAID、IMEI、MAC 等标识；纯儿童 App 不得收集精确位置；混合受众涉及广告或不适合儿童的 SDK 时要使用中性年龄门隔离流量。[Google Families](https://support.google.com/googleplay/android-developer/answer/9893335?hl=en)
- 首发版本建议不接广告 SDK，减少未成年人数据、目标受众和个性化广告风险。
- 有登录墙时，应在 Play Console 提供可持续使用的审核账号和完整操作说明，OTP/MFA 的特殊步骤也必须写明。[Google 审核准备](https://support.google.com/googleplay/android-developer/answer/9859455?hl=en)

## 微信小程序

### 备案、主体、类目和资质

- 工信部 APP 备案规则明确覆盖小程序；新业务必须先备案后开展。备案主体、域名、IP 等信息必须真实一致，小程序内要在显著位置展示备案编号并链接备案系统。[工信部通知](https://www.gov.cn/zhengce/zhengceku/202308/content_6897341.htm?type=mobile-internet)
- 从事“教育”类 APP 互联网信息服务，备案时还应向住所所在地省级通信管理局提交相关主管部门审核同意文件。是否被认定为受监管教育服务，应在提交前向接入商、属地通信管理局和微信确认，不能仅凭页面名称自行判断。[工信部通知第二条第（四）项](https://www.miit.gov.cn/zwgk/zcwj/wjfb/tz/art/2023/art_920db564162e4312916a01bed6540ad8.html)
- 微信要求服务类目与真实功能一致，类目会随政策和平台规则变化，应以提审时后台显示的材料为准。[微信“小程序开放的服务类目”](https://developers.weixin.qq.com/miniprogram/product/material/)
- 若只提供院校、专业、升学政策等信息展示，可核对“教育信息展示”边界；该类目不支持教育视频/直播或课程销售。若 AI Tutor 实质提供学科教学、课程或培训，不应把它包装成纯信息展示，需由微信和主管部门确认准确类目及资质。[微信服务类目](https://developers.weixin.qq.com/miniprogram/product/material/)

上线前由运营主体完成：

1. 微信公众平台注册并认证主体，完成小程序备案。
2. 在“设置 → 基本设置 → 服务类目”按实际功能提交类目和资质。
3. 准备营业执照/主体证照、法定代表人信息，以及后台要求的教育相关许可或合作证明。
4. 若资质尚不具备，先关闭超出已批准类目边界的直播、课程销售或实质培训功能，不要在审核版本隐藏后再远程开启。

### 隐私保护指引和授权流程

- 在小程序管理后台配置《小程序用户隐私保护指引》，声明每一个实际处理的信息类型、用途、插件/服务商和联系方式。只有已声明的信息对应的隐私接口或组件才能调用。[微信隐私保护指引内容说明](https://developers.weixin.qq.com/miniprogram/dev/framework/user-privacy/miniprogram-intro.html)
- 自 2023-10-17 起，涉及个人信息的小程序必须先同步用户已阅读并同意隐私规则，才可调用平台隐私接口。应使用 `wx.getPrivacySetting` 判断是否待授权，并通过 `button open-type="agreePrivacyAuthorization"` 或文档规定流程同步同意；如有按需场景，可结合 `wx.requirePrivacyAuthorize` / `wx.onNeedPrivacyAuthorization`。[微信隐私授权开发指南](https://developers.weixin.qq.com/miniprogram/dev/framework/user-privacy/PrivacyAuthorize.html)
- 微信隐私授权只解决微信平台隐私接口调用条件，不能替代中国法律要求的不满 14 周岁监护人同意，也不能替代单独的第三方 AI 数据共享告知。

### 正式网络域名

- 小程序只能向后台登记的服务器域名通信；`wx.request`、上传、下载必须使用 HTTPS，WebSocket 使用 WSS。域名不能是 IP 或 `localhost`，必须完成 ICP 备案；证书需有效、域名匹配、信任链完整，TLS 至少支持 1.2。[微信网络文档](https://developers.weixin.qq.com/miniprogram/dev/framework/ability/network.html)
- AppSecret 和微信服务端 API 调用必须保留在后端，不能放入小程序包；`api.weixin.qq.com` 不能作为小程序服务器域名直接调用。[微信网络文档](https://developers.weixin.qq.com/miniprogram/dev/framework/ability/network.html)
- 提审前关闭开发工具中的“不校验合法域名、TLS 版本及 HTTPS 证书”，分别在真机体验版和正式配置下验证登录、协议、API、图片/文件和注销流程。

## 中国大陆公开合规边界

### APP/小程序备案

- 在中国境内提供互联网信息服务的 APP 主办者必须备案，未备案不得开展服务；分发平台不得为未备案 APP 提供分发。新 App 应先备案再上线。[工信部信管〔2023〕105号](https://www.miit.gov.cn/zwgk/zcwj/wjfb/tz/art/2023/art_920db564162e4312916a01bed6540ad8.html)
- 备案信息包括主办者真实身份、服务信息、域名/IP 等；已有网站备案的主体通常只需补充 APP 信息。取得备案号后要在 App 显著位置展示，并链接工信部备案系统。[工信部解读](https://www.miit.gov.cn/jgsj/xgj/hlwgl/art/2023/art_564bf0759d7e41d5b4aa8ce4996b9e84.html)

### 生成式 AI、深度合成和内容标识

- 《生成式人工智能服务管理暂行办法》适用于利用生成式 AI 向境内公众提供文本、图片、音频、视频等生成服务；内部研发且不向境内公众提供的情形不适用。提供者需公开适用人群/场合/用途，保护用户输入和使用记录，防范未成年人过度依赖，设置投诉举报入口，并承担内容安全义务。[暂行办法，2023-08-15 起施行](https://www.cac.gov.cn/2023-07/13/c_1690898327029107.htm)
- 具有舆论属性或者社会动员能力的生成式 AI 服务，应按规定开展安全评估和算法备案。直接调用已备案模型 API 的应用/功能由地方网信办登记；已上线应用应公示模型名称及备案号或上线编号。[国家网信办 2026-01-09 公告](https://www.cac.gov.cn/2026-01/09/c_1769688009588554.htm)
- 智能对话、智能写作等可能引起混淆的深度合成内容需要显著标识；服务方还需内容审核、日志、投诉举报和违法内容处置机制。[深度合成管理规定，2023-01-10 起施行](https://www.cac.gov.cn/2022-12/11/c_1672221949354811.htm)
- 自 2025-09-01 起，生成合成内容标识要求进一步细化：文本、音频、图片、视频、虚拟场景需要相应显式标识；下载、复制、导出时也要保留符合要求的显式标识，并按适用规则加入元数据隐式标识；用户协议要说明标识方式。[标识办法答问](https://www.cac.gov.cn/2025-03/14/c_1743654685896173.htm)

**对模型路线的工程判断（属于基于官方规则的风险推断）：** 若把学生身份、档案、成绩或聊天内容发送给境外 AI API，会同时涉及生成式 AI 服务登记/备案、第三方处理和数据出境问题。首发中国大陆版的低风险路线是：使用已备案的境内模型/API，完成属地应用登记，公示模型与编号，并只发送完成任务所必需的去标识化内容。在属地网信部门确认前，不应把未备案/未登记的境外模型作为中国大陆生产默认模型。

### 未成年人、数据最小化和跨境

- 不满 14 周岁未成年人的个人信息属于敏感个人信息；处理前需要监护人同意，并制定专门规则。儿童信息应遵守正当必要、目的明确、最短保存、加密、访问控制和删除等要求。[个人信息保护法](https://www.cac.gov.cn/2021-08/20/c_1631050028355286.htm)、[儿童个人信息网络保护规定](https://www.cac.gov.cn/2019-08/23/c_1124913903.htm)
- 面向未成年人的在线教育产品应按不同年龄阶段提供适龄服务；不得通过自动化决策向未成年人进行商业营销，不得强制同意非必要信息处理才能使用基本功能。[未成年人网络保护条例，2024-01-01 起施行](https://www.samr.gov.cn/wljys/gzzd/art/2024/art_43b2ac59aefd427aabe333df54d68f0a.html)
- 向境外提供个人信息，即使未达到安全评估/标准合同数量门槛，也仍需依法履行充分告知、个人单独同意和个人信息保护影响评估。未成年人信息属于敏感个人信息，不能套用“不满 10 万人普通个人信息”的一般豁免。[促进和规范数据跨境流动规定，2024-03-22](https://www.cac.gov.cn/2024-03/22/c_1712776611775634.htm)

## 提交前五天执行表

### 第 1 天：确定能否进入中国大陆生产

- [ ] 运营主体营业执照/证照、域名实名、ICP备案、APP/小程序备案状态已确认。
- [ ] 向接入商/属地通信管理局确认“教育”前置审核文件；向微信确认实际服务类目。
- [ ] 确定中国大陆 AI 模型：已备案模型、提供商、备案号、属地应用登记负责人和预计完成时间。
- [ ] 若备案、教育资质或 AI 登记尚未具备，改为合规内测/延期大陆生产，不用隐藏功能规避审核。

### 第 2 天：补齐 P0 产品能力

- [ ] 每条 AI 回答有举报按钮，后端有举报记录、状态和处置入口。
- [ ] 模型调用前后有内容安全过滤；覆盖自残、性内容、欺凌、违法、作弊、儿童剥削和隐私泄露。
- [ ] AI 回答有显式标识；复制/导出保持标识。
- [ ] AI 首次使用有独立第三方数据告知、主动同意和撤回入口。
- [ ] 年龄分流与监护人同意可审计；未同意者仍能使用非 AI、非必要信息的基础功能。

### 第 3 天：公开文档和删除闭环

- [ ] 隐私政策、用户协议、未成年人规则、AI 使用说明均使用真实主体、真实邮箱、真实生效日期。
- [ ] 将仓库已提供的 `/legal/privacy` 与 `/legal/account-deletion` 部署到正式 HTTPS API 域名，核对真实主体、邮箱、版本和证书后填写到平台后台。
- [ ] 实测注销后认证账号、档案、考试、目标、任务、AI 对话、学习记忆和关联身份均删除或按声明合法保留。
- [ ] App Store Privacy Label 和 Google Data safety 逐 SDK 核对完成。

### 第 4 天：构建与平台后台

- [ ] iOS 使用 Xcode 26+ / iOS 26 SDK，检查 Privacy Manifest 与 Required Reason API。
- [ ] Android `targetSdkVersion >= 36`，完成 Data safety、目标受众、内容评级和账号删除 URL。
- [ ] 微信完成备案、服务类目、隐私指引、request 合法域名、有效 HTTPS/TLS 证书。
- [ ] 若 iOS 增加微信/Google 登录，同时提供符合 Apple 4.8 的等价登录（通常是 Sign in with Apple）。

### 第 5 天：审核包和应急预案

- [ ] 固定审核账号已预置完整档案、考试、目标、任务和 AI 示例，且不会因验证码过期失效。
- [ ] 审核说明写清 AI 功能、数据来源、官方升学信息免责声明、举报入口、注销入口和非显而易见功能。
- [ ] 后端、数据库、AI、邮件/客服在整个审核期持续在线；健康检查和错误告警已启用。
- [ ] 对正式 API 运行 `pnpm release:smoke -- https://你的API域名`，确认全部只读部署检查通过。
- [ ] 完成真实 iPhone、Android 和微信真机的首次同意、拒绝同意、网络失败、登录、AI 举报、删除账号和重新注册回归。
- [ ] 准备一键关闭 AI 的服务端开关；内容安全、模型或登记出现问题时可保留非 AI 学习与升学信息功能。

## 需要运营方立即提供或确认的材料

1. 运营主体法定全称、统一社会信用代码、注册地址、营业执照和法定代表人/负责人信息。
2. 正式产品名、iOS Bundle ID、Android package name、微信 AppID、正式域名和云服务接入商。
3. ICP/APP/小程序备案号或当前申请状态；教育类主管部门审核同意文件或属地书面答复。
4. 真实客服邮箱、投诉举报渠道、隐私负责人，以及账号删除请求的处理方式和时限。
5. 中国大陆生产 AI 服务商、模型名称、模型备案号和应用登记/上线编号。
6. Apple Developer、Google Play Console、微信公众平台的主体类型与认证状态。
7. 是否首发收费、订阅、课程销售、直播或广告；这些选择会显著改变支付、教育类目和未成年人审核要求。

## 必须持续复核的页面

平台规则会更新，正式提交当天再次核对：

- [Apple App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/)
- [Apple Upcoming Requirements](https://developer.apple.com/news/upcoming-requirements/)
- [Google Play Policy Deadlines](https://support.google.com/googleplay/android-developer/table/12921780?hl=en)
- [Google User Data](https://support.google.com/googleplay/android-developer/answer/10144311?hl=en)
- [微信小程序开放的服务类目](https://developers.weixin.qq.com/miniprogram/product/material/)
- [微信小程序隐私授权开发指南](https://developers.weixin.qq.com/miniprogram/dev/framework/user-privacy/PrivacyAuthorize.html)
- [工信部 ICP/IP/域名备案管理系统](https://beian.miit.gov.cn/)
- [国家网信办生成式人工智能服务备案公告](https://www.cac.gov.cn/2024-04/02/c_1713729983803145.htm)
- [互联网信息服务算法备案系统](https://beian.cac.gov.cn/)

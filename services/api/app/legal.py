from .config import Settings
from .schemas import LegalDocument, LegalDocumentSection, LegalPolicyBundle


def build_legal_policy_bundle(settings: Settings) -> LegalPolicyBundle:
    operator = settings.legal_operator_name.strip() or "待配置运营主体"
    contact = settings.legal_contact_email.strip()
    shared = {
        "version": settings.legal_policy_version,
        "effective_date": settings.legal_policy_effective_date,
    }
    provider_name = settings.ai_provider_display_name.strip() or "第三方 AI 服务商"
    filing_text = f"（服务备案/上线编号：{settings.ai_service_filing_number.strip()}）" if settings.ai_service_filing_number.strip() else ""
    documents = [
        LegalDocument(
            key="terms",
            title="用户服务协议",
            **shared,
            sections=[
                LegalDocumentSection(heading="服务说明", body="海冬青升学 AI 提供学习目标、成绩记录、学习计划、AI 辅导和升学信息参考服务。升学信息与 AI 内容不构成录取承诺，用户应以教育主管部门和招生院校最新公告为准。"),
                LegalDocumentSection(heading="账号责任", body="用户应提供真实、必要的信息并妥善保管登录凭据，不得利用服务侵害他人权益、绕过安全限制或传播违法有害内容。"),
                LegalDocumentSection(heading="变更与终止", body="重大服务或协议变更将通过产品内提示告知。用户可以在账号与隐私页面退出登录或永久注销账号。"),
            ],
        ),
        LegalDocument(
            key="privacy",
            title="隐私政策",
            **shared,
            sections=[
                LegalDocumentSection(heading="处理的信息", body="为提供核心功能，我们处理登录标识、学生档案、考试成绩、学习目标、任务记录、AI 对话、学习记忆，以及用于安全审计的必要设备与服务日志。不会要求用户提交身份证号、银行卡号、精确住址或医疗信息。"),
                LegalDocumentSection(heading="使用目的", body="个人信息仅用于身份认证、跨端同步、生成学习计划、提供个性化辅导、保障安全和改进服务。不会把学生成绩或对话用于与核心服务无关的广告画像。"),
                LegalDocumentSection(heading="共享与第三方处理", body=f"账号与学习数据由运营者委托的云数据库和身份认证服务处理。AI Tutor 仅在用户单独同意后，将完成本次回答所必需的去标识化问题与学习上下文发送给 {provider_name}{filing_text}；模型请求关闭服务端训练存储。不会出售学生个人信息。"),
                LegalDocumentSection(heading="保存与删除", body="账号及学习数据在账号存续期间保存；用户永久注销后立即删除业务数据库中的账号和关联学习数据。为安全、防欺诈或履行法定义务必须保留的最少日志，仅在相应目的和法定期限内保存，到期删除或匿名化。"),
                LegalDocumentSection(heading="用户权利", body="用户可以访问、更正、导出或删除个人信息，关闭学习记忆并永久注销账号。隐私问题可联系运营者：" + operator + (f"，邮箱 {contact}" if contact else "；隐私邮箱待配置")),
            ],
        ),
        LegalDocument(
            key="minor_protection",
            title="未成年人个人信息保护规则",
            **shared,
            sections=[
                LegalDocumentSection(heading="年龄确认", body="服务会以最少必要方式确认用户所属年龄范围。未满十四周岁用户必须由监护人阅读并同意本规则后使用。"),
                LegalDocumentSection(heading="最少必要", body="未成年人数据仅用于学习和升学功能，不使用人格、心理健康或家庭经济状况等敏感标签进行商业画像。"),
                LegalDocumentSection(heading="监护人权利", body="监护人可以联系运营者查询、更正或删除未成年人的个人信息，也可以撤回同意并注销账号。"),
            ],
        ),
        LegalDocument(
            key="ai_notice",
            title="AI 与升学信息使用说明",
            **shared,
            sections=[
                LegalDocumentSection(heading="AI 能力边界", body="AI 可能产生不准确或不完整内容。涉及招生政策、分数线、招生计划和专业限制时，产品应展示来源，用户应复核官方原文。"),
                LegalDocumentSection(heading="非录取承诺", body="目标指数只反映学习进度，冲稳保仅在真实数据齐备后作为候选区间参考；任何结果都不表示录取概率或录取保证。"),
                LegalDocumentSection(heading="安全使用", body="请勿在对话中提交身份证号、银行卡号、精确住址、医疗信息等与学习服务无关的敏感信息。遇到紧急人身安全或健康问题应立即联系监护人和专业机构。"),
                LegalDocumentSection(heading="第三方 AI 数据处理", body=f"AI Tutor 启用时，仅在用户单独同意后，将本次问题及生成回答所必需的去标识化学习上下文发送给 {provider_name}{filing_text}。拒绝该项不会影响成绩、目标、任务和升学资料等非 AI 功能。未满十四周岁用户的首发版本不开放 AI Tutor。"),
            ],
        ),
    ]
    return LegalPolicyBundle(
        operator_name=operator,
        contact_email=contact,
        production_ready=settings.legal_documents_configured,
        ai_enabled=settings.ai_enabled,
        ai_provider_name=provider_name,
        ai_service_filing_number=settings.ai_service_filing_number.strip() or None,
        documents=documents,
    )

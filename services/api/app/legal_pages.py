from html import escape
from urllib.parse import quote

from .config import Settings
from .schemas import LegalPolicyBundle


PAGE_STYLE = """
:root{color-scheme:light;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;color:#18352c;background:#f5f8f4}
*{box-sizing:border-box}body{margin:0}.shell{max-width:880px;margin:0 auto;padding:48px 24px 80px}header{padding:36px;border-radius:24px;background:#173d31;color:white}h1{font-size:34px;margin:8px 0 12px}.eyebrow{color:#d5b064;font-weight:700}.lead{color:#c9d8d1;line-height:1.7;margin:0}.meta{margin:20px 0;padding:18px 22px;border-radius:16px;background:#e3eee8;line-height:1.7}.notice{margin:20px 0;padding:18px 22px;border-left:4px solid #b88a2f;background:#fff5dd;line-height:1.7}.document,.panel{margin-top:20px;padding:28px;border:1px solid #dce9e2;border-radius:20px;background:white}h2{font-size:24px;margin:0 0 6px}h3{font-size:17px;margin:24px 0 8px}p,li{font-size:16px;line-height:1.75}.version{color:#66756c;font-size:14px}.actions{display:flex;flex-wrap:wrap;gap:12px;margin-top:22px}.button{display:inline-block;padding:13px 20px;border-radius:14px;background:#176b4d;color:white;text-decoration:none;font-weight:700}.button.secondary{color:#176b4d;background:#e3eee8}.danger{color:#b42318}.muted,footer{color:#66756c}footer{margin-top:32px;text-align:center;font-size:14px}@media(max-width:560px){.shell{padding:20px 14px 48px}header,.document,.panel{padding:22px}h1{font-size:28px}}
"""


def page_headers(production_ready: bool) -> dict[str, str]:
    headers = {
        "Cache-Control": "public, max-age=300",
        "Content-Language": "zh-CN",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    }
    if not production_ready:
        headers["X-Robots-Tag"] = "noindex, nofollow"
    return headers


def _layout(title: str, lead: str, body: str, operator: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}｜海冬青升学 AI</title><meta name="description" content="{escape(lead, quote=True)}"><style>{PAGE_STYLE}</style></head>
<body><main class="shell"><header><div class="eyebrow">海冬青升学 AI</div><h1>{escape(title)}</h1><p class="lead">{escape(lead)}</p></header>{body}
<footer>运营者：{escape(operator)} · 本页面由正式服务端统一协议源生成</footer></main></body></html>"""


def render_privacy_page(bundle: LegalPolicyBundle) -> str:
    order = {"privacy": 0, "minor_protection": 1, "ai_notice": 2, "terms": 3}
    documents = sorted(bundle.documents, key=lambda item: order[item.key])
    contact = escape(bundle.contact_email) if bundle.contact_email else "隐私联系邮箱待配置"
    meta = (
        f'<section class="meta"><strong>运营者：</strong>{escape(bundle.operator_name)}<br>'
        f'<strong>隐私联系：</strong>{contact}<br><strong>当前版本：</strong>{escape(documents[0].version)}'
        f'　<strong>生效日期：</strong>{documents[0].effective_date.isoformat()}</section>'
    )
    warning = "" if bundle.production_ready else '<section class="notice"><strong>开发环境提示：</strong>正式运营主体或隐私邮箱尚未配置，本页面不能作为正式提审地址。</section>'
    content = []
    for document in documents:
        sections = "".join(
            f"<h3>{escape(section.heading)}</h3><p>{escape(section.body)}</p>"
            for section in document.sections
        )
        content.append(
            f'<article class="document" id="{document.key}"><h2>{escape(document.title)}</h2>'
            f'<div class="version">版本 {escape(document.version)} · 生效日期 {document.effective_date.isoformat()}</div>{sections}</article>'
        )
    body = meta + warning + "".join(content) + '<div class="actions"><a class="button secondary" href="/legal/account-deletion">账号与数据删除说明</a></div>'
    return _layout("隐私政策与用户规则", "了解我们处理哪些学习数据、为什么处理，以及你如何访问、更正、导出或删除这些数据。", body, bundle.operator_name)


def render_account_deletion_page(settings: Settings) -> str:
    operator = settings.legal_operator_name.strip() or "待配置运营主体"
    email = settings.legal_contact_email.strip()
    if email:
        subject = quote("海冬青升学 AI 账号删除申请")
        body = quote("请删除我的海冬青升学 AI 账号及关联数据。\n\n用于核验账号的登录邮箱或微信端说明：\n")
        contact = f'<a class="button" href="mailto:{escape(email, quote=True)}?subject={subject}&body={body}">发送账号删除申请</a>'
    else:
        contact = '<span class="danger">隐私联系邮箱尚未配置，正式上线前必须补齐。</span>'
    readiness = settings.legal_documents_configured
    warning = "" if readiness else '<section class="notice"><strong>开发环境提示：</strong>当前缺少真实运营主体或联系邮箱，不能提交应用商店审核。</section>'
    body = f"""{warning}<section class="panel"><h2>在 App 或小程序内立即注销</h2>
<ol><li>登录海冬青升学 AI。</li><li>进入“账号与隐私”。</li><li>选择“永久注销账号”，连续完成两次确认。</li></ol>
<p>确认后，系统立即删除账号身份、学生档案、考试、升学目标、学习任务、AI 对话、学习记忆、会员权益和双端关联。操作无法撤销。</p></section>
<section class="panel"><h2>无法登录或已经卸载应用</h2><p>可通过下方渠道发起删除申请。请仅提供用于核验账号的登录邮箱或微信端说明，不要发送身份证号、成绩明细或聊天内容。</p>
<div class="actions">{contact}</div><p class="muted">运营者核验账号归属后将在 15 个工作日内完成处理并回复结果；法律法规要求保留的最少记录除外，如发生此情况会说明依据、范围和期限。</p></section>
<section class="panel"><h2>只删除部分信息</h2><p>如不希望注销整个账号，可在产品内更正学习档案、关闭或删除 AI 学习记忆，也可以复制个人数据副本。</p>
<div class="actions"><a class="button secondary" href="/legal/privacy">查看隐私政策</a></div></section>"""
    return _layout("账号与数据删除", "即使已经卸载应用或无法登录，你仍可申请删除海冬青升学 AI 账号及关联数据。", body, operator)

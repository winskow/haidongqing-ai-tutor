import asyncio
import hashlib
import logging
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from .auth import AuthenticatedIdentity, CurrentUser, get_authenticated_identity, issue_session_token
from .config import Settings, get_settings
from .legal import build_legal_policy_bundle
from .legal_pages import page_headers, render_account_deletion_page, render_privacy_page
from .providers import ContentSafetyError, MockProvider, OpenAIProvider
from .request_limits import RequestBodyLimitMiddleware
from .repositories import Repository, RepositorySchemaError, SQLiteRepository, SupabaseRepository
from .runtime_metrics import RuntimeMetrics
from .schemas import (
    AccountDataExport, AccountDeletionInput, AccountLinkClaimInput, AccountLinkCode, AccountOverview, AdmissionCoverageReport, AdmissionHistoryResponse, AdmissionProgram, AdmissionRankTableResponse, AdmissionScoreLinesResponse, AdmissionsHubResponse,
    AdmissionRecommendationInput, AdmissionRecommendationResponse, AuthSession,
    AuthUser, ChatRequest, ChatResponse, ContentReport, ContentReportInput, ContentReportReviewInput, ContentReportStatus, Conversation, ExamInput, ExamRecord,
    GoalInput, LearningDashboard, LearningGoal, LegalConsentInput, LegalConsentStatus, LegalPolicyBundle, MemoryOverview,
    MemorySettingsUpdate, OperationsContentReport, OperationsRuntimeMetrics, PlanRequest, Profile, ProfileInput, ProvincePolicy, StudyTask,
    TaskUpdate, TutorAvailability, WechatLoginInput, WeeklyReview,
)
from .learning import LearningService
from .admissions import AdmissionsService
from .tutor import TutorService

logger = logging.getLogger(__name__)
LINK_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
runtime_metrics = RuntimeMetrics()
settings = get_settings()
production_configuration_errors = settings.production_configuration_errors()
if settings.app_env == "production" and production_configuration_errors:
    raise RuntimeError("Production configuration is incomplete: " + "; ".join(production_configuration_errors))
development_api_docs = settings.app_env == "development"
app = FastAPI(
    title="海冬青升学 AI API",
    version="0.44.0",
    docs_url="/docs" if development_api_docs else None,
    redoc_url="/redoc" if development_api_docs else None,
    openapi_url="/openapi.json" if development_api_docs else None,
)
app.add_middleware(RequestBodyLimitMiddleware, max_body_bytes=settings.max_request_body_bytes)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origin_list, allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Operations-Key"], expose_headers=["X-Request-ID"])


@app.middleware("http")
async def add_security_and_trace_headers(request: Request, call_next):
    supplied_request_id = request.headers.get("X-Request-ID", "")
    request_id = supplied_request_id if 0 < len(supplied_request_id) <= 64 and all(character.isalnum() or character in "-_." for character in supplied_request_id) else secrets.token_hex(12)
    started = time.perf_counter()
    response_status = 500
    runtime_metrics.begin_request()
    try:
        response = await call_next(request)
        response_status = response.status_code
    except Exception:
        logger.exception("Unhandled request failure request_id=%s method=%s path=%s", request_id, request.method, request.url.path)
        raise
    finally:
        runtime_metrics.complete_request(response_status, time.perf_counter() - started)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if settings.app_env == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    logger.info(
        "request_id=%s method=%s path=%s status=%s duration_ms=%.1f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - started) * 1000,
    )
    return response


@lru_cache
def get_repository() -> Repository:
    if settings.supabase_configured:
        return SupabaseRepository(settings.supabase_url, settings.supabase_service_role_key)
    return SQLiteRepository(settings.database_file)


@lru_cache
def get_tutor_service() -> TutorService:
    provider_name = settings.ai_provider.lower()
    if provider_name == "openai" and settings.openai_api_key:
        provider = OpenAIProvider(settings.openai_api_key, settings.openai_model, settings.openai_moderation_model)
    else:
        if provider_name != "mock":
            logger.warning("AI provider '%s' is unavailable; falling back to MockProvider", provider_name)
        provider = MockProvider()
    return TutorService(get_repository(), provider)


@lru_cache
def get_learning_service() -> LearningService:
    return LearningService(get_repository())


@lru_cache
def get_admissions_service() -> AdmissionsService:
    return AdmissionsService(get_repository())


async def get_current_user(
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    repository: Repository = Depends(get_repository),
) -> CurrentUser:
    user_id = await repository.find_identity(identity.provider, identity.subject)
    if not user_id:
        # Supabase and local Demo identities are provisioned on their first API call.
        # WeChat identities are provisioned only by /auth/wechat, so a deleted
        # account cannot be silently recreated by replaying an old app session.
        if identity.provider == "wechat_miniprogram":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号已注销，请重新登录")
        user_id = await repository.resolve_identity(
            identity.provider, identity.subject, identity.email,
            settings.free_ai_daily_message_limit,
        )
    return CurrentUser(id=user_id, email=identity.email, provider=identity.provider, subject=identity.subject)


async def get_ai_authorized_user(
    user: CurrentUser = Depends(get_current_user),
    repository: Repository = Depends(get_repository),
) -> CurrentUser:
    if not settings.ai_enabled:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="AI Tutor 当前已暂停，其他功能仍可正常使用")
    consent = await repository.get_legal_consent(user.id, settings.legal_policy_version)
    if not consent.accepted or consent.requires_renewal:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="请先阅读并同意当前版本的协议")
    if consent.age_group == "minor_under_14":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="首发版本暂不向未满14周岁用户开放 AI Tutor")
    if not consent.ai_data_consent:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="请先在协议与隐私页面单独同意 AI 数据处理")
    return user


async def require_operations_access(x_operations_key: str = Header(default="", alias="X-Operations-Key")) -> None:
    configured_key = settings.operations_api_key
    if len(configured_key) < 32 or configured_key in {"replace-with-at-least-32-random-characters", "development-only-change-me"}:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="运营审核接口尚未安全配置")
    if not secrets.compare_digest(x_operations_key, configured_key):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="运营审核凭据无效")


async def build_account_overview(user_id: str, repository: Repository) -> AccountOverview:
    return AccountOverview(
        user_id=user_id,
        identities=await repository.list_identities(user_id),
        entitlement=await repository.get_entitlement(user_id, settings.free_ai_daily_message_limit),
    )


@app.get("/health")
async def health():
    return {
        "status": "ok", "version": "0.44.0",
        "ai_enabled": settings.ai_enabled,
        "ai_provider": type(get_tutor_service().provider).__name__,
        "data_store": type(get_repository()).__name__,
        "wechat_miniprogram": "configured" if settings.wechat_miniprogram_configured else "not_configured",
        "legal_documents": "configured" if settings.legal_documents_configured else "not_configured",
    }


@app.get("/ready")
async def readiness(repository: Repository = Depends(get_repository)):
    errors = settings.production_configuration_errors()
    data_store_ready = False
    try:
        await asyncio.wait_for(repository.check_connection(), timeout=3.0)
        data_store_ready = True
    except RepositorySchemaError:
        logger.warning("Readiness data store schema check failed")
        errors.append("数据存储 Migration 未更新到当前版本")
    except Exception as error:
        logger.warning("Readiness data store check failed error_type=%s", type(error).__name__)
        errors.append("数据存储当前无法访问")
    payload = {
        "status": "ready" if not errors else "not_ready",
        "environment": settings.app_env,
        "features": {"ai_tutor": "enabled" if settings.ai_enabled else "disabled"},
        "checks": {
            "data_store": data_store_ready,
            "supabase": settings.supabase_configured,
            "openai": not settings.ai_enabled or settings.openai_configured,
            "wechat_miniprogram": settings.wechat_miniprogram_configured,
            "legal_documents": settings.legal_documents_configured,
            "demo_auth_disabled": not settings.allow_demo_auth,
            "session_signing_key": len(settings.session_signing_key) >= 32 and settings.session_signing_key not in {"development-only-change-me", "replace-with-at-least-32-random-characters"},
            "production_origins": not any("ALLOWED_ORIGINS" in error for error in errors),
        },
        "errors": errors,
    }
    return JSONResponse(payload, status_code=200 if not errors else 503)


@app.get("/legal/privacy", response_class=HTMLResponse, include_in_schema=False)
async def public_privacy_policy():
    bundle = build_legal_policy_bundle(settings)
    return HTMLResponse(render_privacy_page(bundle), headers=page_headers(bundle.production_ready))


@app.get("/legal/account-deletion", response_class=HTMLResponse, include_in_schema=False)
async def public_account_deletion():
    return HTMLResponse(
        render_account_deletion_page(settings),
        headers=page_headers(settings.legal_documents_configured),
    )


@app.get("/api/v1/legal/policies", response_model=LegalPolicyBundle)
async def read_legal_policies():
    return build_legal_policy_bundle(settings)


@app.get("/api/v1/legal/consent", response_model=LegalConsentStatus)
async def read_legal_consent(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.get_legal_consent(user.id, settings.legal_policy_version)


@app.put("/api/v1/legal/consent", response_model=LegalConsentStatus)
async def save_legal_consent(payload: LegalConsentInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    if settings.app_env != "development" and not settings.legal_documents_configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="运营主体或隐私联系方式尚未配置")
    if payload.policy_version != settings.legal_policy_version:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="协议已经更新，请重新阅读并确认")
    return await repository.save_legal_consent(user.id, payload, settings.legal_policy_version)


@app.post("/api/v1/auth/wechat", response_model=AuthSession)
async def wechat_login(payload: WechatLoginInput, repository: Repository = Depends(get_repository)):
    if not settings.wechat_miniprogram_configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="微信小程序登录尚未配置")
    if settings.session_signing_key == "development-only-change-me" or len(settings.session_signing_key) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="服务端会话签名密钥尚未安全配置")
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(
                "https://api.weixin.qq.com/sns/jscode2session",
                params={
                    "appid": settings.wechat_miniprogram_app_id,
                    "secret": settings.wechat_miniprogram_app_secret,
                    "js_code": payload.code,
                    "grant_type": "authorization_code",
                },
            )
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="微信登录服务暂时不可用") from exc
    openid = result.get("openid")
    if not openid:
        logger.warning("WeChat login rejected: %s", result.get("errcode"))
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="微信登录凭据无效")
    user_id = await repository.resolve_identity(
        "wechat_miniprogram", str(openid), free_daily_limit=settings.free_ai_daily_message_limit,
    )
    account = await build_account_overview(user_id, repository)
    return AuthSession(
        access_token=issue_session_token(str(openid), "wechat_miniprogram", settings),
        expires_in=settings.session_ttl_seconds,
        user=AuthUser(id=user_id),
        account=account,
    )


@app.get("/api/v1/account", response_model=AccountOverview)
async def read_account(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await build_account_overview(user.id, repository)


@app.get("/api/v1/account/export", response_model=AccountDataExport)
async def export_account_data(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    conversation_id, conversation_title = await repository.get_or_create_conversation(user.id)
    summary = await repository.get_conversation_summary(user.id, conversation_id)
    return AccountDataExport(
        generated_at=datetime.now(timezone.utc),
        account=await build_account_overview(user.id, repository),
        legal_consent=await repository.get_legal_consent(user.id, settings.legal_policy_version),
        profile=await repository.get_profile(user.id),
        exams=await repository.list_exams(user.id, limit=10_000),
        goal=await repository.get_goal(user.id),
        tasks=await repository.list_tasks(user.id, date(2000, 1, 1), date(2100, 12, 31)),
        weekly_reviews=await repository.list_reviews(user.id, limit=1_000),
        conversation=Conversation(
            id=conversation_id,
            title=conversation_title,
            messages=await repository.list_messages(user.id, conversation_id),
        ),
        memory=MemoryOverview(
            enabled=await repository.get_memory_enabled(user.id),
            conversation_summary=summary.summary if summary else None,
            memories=await repository.list_memories(user.id, limit=1_000),
        ),
        content_reports=await repository.list_content_reports(user.id, limit=1_000),
    )


@app.delete("/api/v1/account", status_code=204)
async def delete_account(payload: AccountDeletionInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    try:
        await repository.delete_account(user.id, user.provider, user.subject)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        logger.exception("Account deletion could not finish across the app database and external Auth")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="账号注销尚未完全完成，请重试",
        ) from exc


@app.get("/api/v1/admissions/provinces", response_model=list[ProvincePolicy])
async def list_admission_provinces(
    _user: CurrentUser = Depends(get_current_user),
    service: AdmissionsService = Depends(get_admissions_service),
):
    return service.list_policies()


@app.get("/api/v1/admissions/coverage", response_model=AdmissionCoverageReport)
async def read_admission_coverage(
    _user: CurrentUser = Depends(get_current_user),
    service: AdmissionsService = Depends(get_admissions_service),
):
    return service.coverage()


@app.get("/api/v1/admissions/hub", response_model=AdmissionsHubResponse)
async def read_admissions_hub(
    province_code: str = Query(default="ZJ", min_length=2, max_length=10),
    category: str = Query(default="全部", max_length=20),
    limit: int = Query(default=30, ge=1, le=100),
    _user: CurrentUser = Depends(get_current_user),
    service: AdmissionsService = Depends(get_admissions_service),
):
    try:
        return await service.hub(province_code, category, limit)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/admissions/programs", response_model=list[AdmissionProgram])
async def list_admission_programs(
    province_code: str = Query(default="ZJ", min_length=2, max_length=10),
    admission_year: int | None = Query(default=None, ge=2020, le=2100),
    keyword: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=100),
    _user: CurrentUser = Depends(get_current_user),
    service: AdmissionsService = Depends(get_admissions_service),
):
    try:
        return await service.list_programs(province_code, admission_year, keyword, limit)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/admissions/history", response_model=AdmissionHistoryResponse)
async def list_admission_history(
    province_code: str = Query(default="ZJ", min_length=2, max_length=10),
    keyword: str = Query(default="", max_length=100),
    admission_year: int | None = Query(default=None, ge=2020, le=2100),
    batch: str = Query(default="", max_length=30),
    target_rank: int | None = Query(default=None, ge=1, le=10_000_000),
    limit: int = Query(default=30, ge=1, le=100),
    _user: CurrentUser = Depends(get_current_user),
    service: AdmissionsService = Depends(get_admissions_service),
):
    try:
        return await service.history(province_code, keyword, admission_year, batch, target_rank, limit)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/admissions/score-lines", response_model=AdmissionScoreLinesResponse)
async def list_admission_score_lines(
    province_code: str = Query(default="ZJ", min_length=2, max_length=10),
    admission_year: int | None = Query(default=None, ge=2020, le=2100),
    _user: CurrentUser = Depends(get_current_user),
    service: AdmissionsService = Depends(get_admissions_service),
):
    try:
        return await service.score_lines(province_code, admission_year)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/admissions/rank-table", response_model=AdmissionRankTableResponse)
async def list_admission_rank_table(
    province_code: str = Query(default="ZJ", min_length=2, max_length=10),
    admission_year: int | None = Query(default=None, ge=2020, le=2100),
    candidate_category: str = Query(default="", max_length=30),
    score: int | None = Query(default=None, ge=0, le=1500),
    limit: int = Query(default=1000, ge=1, le=5000),
    _user: CurrentUser = Depends(get_current_user),
    service: AdmissionsService = Depends(get_admissions_service),
):
    try:
        return await service.rank_table(province_code, admission_year, candidate_category, score, limit)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/v1/admissions/recommendations", response_model=AdmissionRecommendationResponse)
async def recommend_admission_programs(
    payload: AdmissionRecommendationInput,
    _user: CurrentUser = Depends(get_current_user),
    service: AdmissionsService = Depends(get_admissions_service),
):
    try:
        return await service.recommend(payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/account/link-code", response_model=AccountLinkCode, status_code=201)
async def create_account_link_code(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    if user.provider == "wechat_miniprogram":
        raise HTTPException(status_code=409, detail="请在 APP 中生成绑定码")
    raw_code = "".join(secrets.choice(LINK_CODE_ALPHABET) for _ in range(10))
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
    await repository.create_account_link_code(
        user.id, hashlib.sha256(raw_code.encode("ascii")).hexdigest(), expires_at,
    )
    return AccountLinkCode(code=f"{raw_code[:5]}-{raw_code[5:]}", expires_at=expires_at)


@app.post("/api/v1/account/link-code/claim", response_model=AuthSession)
async def claim_account_link_code(payload: AccountLinkClaimInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    if user.provider != "wechat_miniprogram":
        raise HTTPException(status_code=409, detail="绑定码只能由微信小程序账号认领")
    raw_code = "".join(character for character in payload.code.upper() if character.isalnum())
    if len(raw_code) != 10:
        raise HTTPException(status_code=422, detail="绑定码格式不正确")
    try:
        target_user_id = await repository.claim_account_link_code(
            user.id, hashlib.sha256(raw_code.encode("ascii")).hexdigest(),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    account = await build_account_overview(target_user_id, repository)
    return AuthSession(
        access_token=issue_session_token(user.subject, "wechat_miniprogram", settings),
        expires_in=settings.session_ttl_seconds,
        user=AuthUser(id=target_user_id),
        account=account,
    )


@app.put("/api/v1/profile", response_model=Profile)
async def save_profile(payload: ProfileInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.upsert_profile(user.id, payload)


@app.get("/api/v1/profile", response_model=Profile)
async def read_profile(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    profile = await repository.get_profile(user.id)
    if not profile: raise HTTPException(status_code=404, detail="尚未建立学生档案")
    return profile


@app.post("/api/v1/exams", response_model=ExamRecord, status_code=201)
async def create_exam(payload: ExamInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.create_exam(user.id, payload)


@app.get("/api/v1/exams", response_model=list[ExamRecord])
async def list_exams(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.list_exams(user.id)


@app.put("/api/v1/learning-goal", response_model=LearningGoal)
async def save_learning_goal(payload: GoalInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.upsert_goal(user.id, payload)


@app.get("/api/v1/learning-goal", response_model=LearningGoal)
async def read_learning_goal(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    goal = await repository.get_goal(user.id)
    if not goal: raise HTTPException(status_code=404, detail="尚未设置学习目标")
    return goal


@app.get("/api/v1/learning/dashboard", response_model=LearningDashboard)
async def learning_dashboard(user: CurrentUser = Depends(get_current_user), service: LearningService = Depends(get_learning_service)):
    return await service.dashboard(user.id)


@app.post("/api/v1/learning/plan", response_model=list[StudyTask])
async def generate_learning_plan(payload: PlanRequest, user: CurrentUser = Depends(get_current_user), service: LearningService = Depends(get_learning_service)):
    try:
        return await service.generate_plan(user.id, payload.start_date)
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.patch("/api/v1/study-tasks/{task_id}", response_model=StudyTask)
async def update_study_task(task_id: str, payload: TaskUpdate, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    try:
        return await repository.update_task(user.id, task_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/learning/review", response_model=WeeklyReview)
async def create_weekly_review(user: CurrentUser = Depends(get_current_user), service: LearningService = Depends(get_learning_service)):
    return await service.create_review(user.id)


@app.get("/api/v1/learning/reviews", response_model=list[WeeklyReview])
async def list_weekly_reviews(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.list_reviews(user.id)


@app.get("/api/v1/tutor/conversation", response_model=Conversation)
async def read_conversation(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    conversation_id, title = await repository.get_or_create_conversation(user.id)
    messages = await repository.list_messages(user.id, conversation_id)
    return Conversation(id=conversation_id, title=title, messages=messages)


@app.get("/api/v1/tutor/reports", response_model=list[ContentReport])
async def read_own_content_reports(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    return await repository.list_content_reports(user.id, limit=100)


@app.post("/api/v1/tutor/reports", response_model=ContentReport, status_code=201)
async def report_tutor_content(payload: ContentReportInput, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    try:
        return await repository.create_content_report(user.id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/v1/operations/content-reports", response_model=list[OperationsContentReport])
async def read_content_reports_for_operations(
    report_status: ContentReportStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _: None = Depends(require_operations_access),
    repository: Repository = Depends(get_repository),
):
    return await repository.list_content_reports_for_operations(report_status, limit)


@app.get("/api/v1/operations/runtime", response_model=OperationsRuntimeMetrics)
async def read_runtime_metrics(_: None = Depends(require_operations_access)):
    return OperationsRuntimeMetrics(
        app_version=app.version,
        environment=settings.app_env,
        **runtime_metrics.snapshot(),
    )


@app.patch("/api/v1/operations/content-reports/{report_id}", response_model=OperationsContentReport)
async def review_content_report(
    report_id: str,
    payload: ContentReportReviewInput,
    _: None = Depends(require_operations_access),
    repository: Repository = Depends(get_repository),
):
    try:
        return await repository.review_content_report(report_id, payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/v1/tutor/status", response_model=TutorAvailability)
async def tutor_availability(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    consent = await repository.get_legal_consent(user.id, settings.legal_policy_version)
    current_consent = consent.accepted and not consent.requires_renewal
    under_14 = consent.age_group == "minor_under_14"
    available = settings.ai_enabled and current_consent and not under_14 and consent.ai_data_consent
    reason = None
    if not settings.ai_enabled:
        reason = "AI Tutor 当前已暂停，其他功能仍可正常使用"
    elif not current_consent:
        reason = "请先阅读并同意当前版本的协议"
    elif under_14:
        reason = "首发版本暂不向未满14周岁用户开放 AI Tutor"
    elif not consent.ai_data_consent:
        reason = "请先在协议与隐私页面单独同意 AI 数据处理"
    return TutorAvailability(
        enabled=settings.ai_enabled,
        available=available,
        provider_name=settings.ai_provider_display_name,
        consent_required=not current_consent or not consent.ai_data_consent,
        can_request_consent=settings.ai_enabled and not under_14,
        reason=reason,
    )


@app.get("/api/v1/tutor/memory", response_model=MemoryOverview)
async def read_memory(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    conversation_id, _ = await repository.get_or_create_conversation(user.id)
    summary = await repository.get_conversation_summary(user.id, conversation_id)
    return MemoryOverview(
        enabled=await repository.get_memory_enabled(user.id),
        conversation_summary=summary.summary or None if summary else None,
        memories=await repository.list_memories(user.id),
    )


@app.put("/api/v1/tutor/memory/settings", response_model=MemoryOverview)
async def update_memory_settings(payload: MemorySettingsUpdate, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    conversation_id, _ = await repository.get_or_create_conversation(user.id)
    summary = await repository.get_conversation_summary(user.id, conversation_id)
    messages = await repository.list_messages(user.id, conversation_id)
    await repository.save_conversation_summary(
        user.id, conversation_id, summary.summary if summary else "", len(messages),
    )
    await repository.set_memory_enabled(user.id, payload.enabled)
    return MemoryOverview(
        enabled=payload.enabled,
        conversation_summary=summary.summary or None if summary else None,
        memories=await repository.list_memories(user.id),
    )


@app.delete("/api/v1/tutor/memory", status_code=204)
async def clear_memory(user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    await repository.clear_memories(user.id)


@app.delete("/api/v1/tutor/memory/{memory_id}", status_code=204)
async def delete_memory(memory_id: str, user: CurrentUser = Depends(get_current_user), repository: Repository = Depends(get_repository)):
    if not await repository.delete_memory(user.id, memory_id):
        raise HTTPException(status_code=404, detail="学习记忆不存在")


@app.post("/api/v1/tutor/chat", response_model=ChatResponse)
async def tutor_chat(payload: ChatRequest, background_tasks: BackgroundTasks, user: CurrentUser = Depends(get_ai_authorized_user), service: TutorService = Depends(get_tutor_service)):
    try:
        conversation_id, message = await service.chat(user.id, payload.message, payload.conversation_id)
        background_tasks.add_task(service.refresh_memory, user.id, conversation_id)
        return ChatResponse(conversation_id=conversation_id, message=message)
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ContentSafetyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except httpx.TimeoutException as exc:
        logger.warning("AI provider request timed out error_type=%s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Tutor 响应超时，本次未扣除应用内次数，请稍后手动重试",
            headers={"Retry-After": "5"},
        ) from exc
    except httpx.HTTPStatusError as exc:
        upstream_status = exc.response.status_code
        if upstream_status in {429, 503}:
            raw_retry_after = exc.response.headers.get("Retry-After", "")
            retry_after = int(raw_retry_after) if raw_retry_after.isdigit() else 30
            retry_after = max(1, min(retry_after, 120))
            logger.warning("AI provider temporarily unavailable upstream_status=%s", upstream_status)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Tutor 当前请求较多，本次未扣除应用内次数，请稍后手动重试",
                headers={"Retry-After": str(retry_after)},
            ) from exc
        logger.exception("AI or data provider returned an unexpected status")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Tutor 暂时无法回答，请稍后重试") from exc
    except httpx.HTTPError as exc:
        logger.exception("AI or data provider request failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Tutor 暂时无法回答，请稍后重试") from exc
    except RuntimeError as exc:
        logger.exception("AI provider returned an invalid response")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Tutor 暂时无法回答，请稍后重试") from exc

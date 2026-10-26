import asyncio
import os
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

os.environ["APP_ENV"] = "development"
os.environ["ALLOW_DEMO_AUTH"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_PATH"] = str(Path(tempfile.gettempdir()) / "haidongqing-api-test.db")

from fastapi.testclient import TestClient

from app.config import get_settings
from app.config import Settings
from app.auth import issue_session_token
from app.main import app, get_admissions_service, get_learning_service, get_repository, get_tutor_service, settings as app_settings
from app.legal_pages import render_account_deletion_page
from app.providers.base import AITextResponse, AIUsage, build_safety_identifier
from app.providers.mock import MockProvider
from app.repositories import RepositorySchemaError, SQLiteRepository
from app.tutor import TutorService


def setup_module():
    get_settings.cache_clear(); get_repository.cache_clear(); get_tutor_service.cache_clear(); get_learning_service.cache_clear(); get_admissions_service.cache_clear()
    path = Path(os.environ["DATABASE_PATH"])
    if path.exists(): path.unlink()


def teardown_module():
    path = Path(os.environ["DATABASE_PATH"])
    if path.exists(): path.unlink()


def accept_ai_consent(client: TestClient, headers: dict[str, str], age_group: str = "adult"):
    response = client.put("/api/v1/legal/consent", headers=headers, json={
        "policy_version": app_settings.legal_policy_version,
        "age_group": age_group,
        "guardian_confirmed": False,
        "ai_data_consent": True,
        "accepted_documents": ["terms", "privacy", "minor_protection", "ai_notice"],
    })
    assert response.status_code == 200
    return response


def test_sqlite_repository_initialization_is_safe_under_concurrent_first_load():
    path = Path(tempfile.gettempdir()) / "haidongqing-api-concurrent-init.db"
    if path.exists():
        path.unlink()
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            repositories = list(pool.map(lambda _: SQLiteRepository(path), range(4)))
        assert len(repositories) == 4
        db = sqlite3.connect(path)
        try:
            columns = {row[1] for row in db.execute("PRAGMA table_info(admission_programs)").fetchall()}
            assert "choice_group_code" in columns
            history_columns = {row[1] for row in db.execute("PRAGMA table_info(admission_historical_results)").fetchall()}
            assert "admitted_count" in history_columns
            assert "tie_breaker" in history_columns
            task_columns = {row[1] for row in db.execute("PRAGMA table_info(study_tasks)").fetchall()}
            assert "knowledge_point" in task_columns
            legal_columns = {row[1] for row in db.execute("PRAGMA table_info(legal_consents)").fetchall()}
            assert {"ai_data_consent", "ai_data_consent_at"} <= legal_columns
            report_columns = {row[1] for row in db.execute("PRAGMA table_info(content_reports)").fetchall()}
            assert {"resolution_message", "reviewed_at", "resolved_at"} <= report_columns
            usage_columns = {row[1] for row in db.execute("PRAGMA table_info(ai_usage_daily)").fetchall()}
            assert {"input_tokens", "output_tokens"} <= usage_columns
            assert db.execute("SELECT count(*) FROM admission_score_line_sources").fetchone()[0] == 7
            assert db.execute("SELECT count(*) FROM admission_score_lines").fetchone()[0] == 39
            assert db.execute("SELECT count(*) FROM admission_rank_table_sources").fetchone()[0] == 2
            assert db.execute("SELECT count(*) FROM admission_rank_table_entries").fetchone()[0] == 976
        finally:
            db.close()
    finally:
        if path.exists():
            path.unlink()


def test_complete_demo_flow_and_isolation():
    first = {"Authorization": "Bearer demo:demo-student-1"}
    second = {"Authorization": "Bearer demo:demo-student-2"}
    profile = {"nickname": "小明", "grade": "高二", "weakest_subject": "数学", "target_university": "浙江大学", "daily_study_minutes": 90}
    with TestClient(app) as client:
        accept_ai_consent(client, first)
        assert client.put("/api/v1/profile", headers=first, json=profile).status_code == 200
        response = client.post("/api/v1/tutor/chat", headers=first, json={"message": "我今天应该先学什么？"})
        assert response.status_code == 200
        assert "小明" in response.json()["message"]["content"]
        history = client.get("/api/v1/tutor/conversation", headers=first).json()
        assert len(history["messages"]) == 2
        assert client.get("/api/v1/tutor/conversation", headers=second).json()["messages"] == []


def test_account_data_export_is_complete_and_user_isolated():
    headers = {"Authorization": "Bearer demo:demo-data-export"}
    other = {"Authorization": "Bearer demo:demo-data-export-other"}
    with TestClient(app) as client:
        accept_ai_consent(client, headers)
        assert client.put("/api/v1/profile", headers=headers, json={"nickname": "导出测试", "grade": "高三"}).status_code == 200
        chat = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "请帮我制定今天的学习安排"})
        assert chat.status_code == 200
        assistant_message_id = chat.json()["message"]["id"]
        report = client.post("/api/v1/tutor/reports", headers=headers, json={
            "message_id": assistant_message_id, "reason": "inaccurate", "detail": "计划与我的时间安排不符",
        })
        assert report.status_code == 201
        assert report.json()["status"] == "pending"
        duplicate = client.post("/api/v1/tutor/reports", headers=headers, json={
            "message_id": assistant_message_id, "reason": "other",
        })
        assert duplicate.status_code == 201
        assert duplicate.json()["id"] == report.json()["id"]
        history = client.get("/api/v1/tutor/conversation", headers=headers).json()["messages"]
        user_message_id = next(item["id"] for item in history if item["role"] == "user")
        assert client.post("/api/v1/tutor/reports", headers=headers, json={
            "message_id": user_message_id, "reason": "other",
        }).status_code == 404
        assert client.post("/api/v1/tutor/reports", headers=other, json={
            "message_id": assistant_message_id, "reason": "harmful",
        }).status_code == 404
        exported = client.get("/api/v1/account/export", headers=headers)
        assert exported.status_code == 200
        payload = exported.json()
        assert payload["profile"]["nickname"] == "导出测试"
        assert payload["account"]["user_id"] == "demo-data-export"
        assert len(payload["conversation"]["messages"]) == 2
        assert next(item for item in payload["conversation"]["messages"] if item["role"] == "assistant")["ai_generated"] is True
        assert next(item for item in payload["conversation"]["messages"] if item["role"] == "user")["ai_generated"] is False
        assert payload["generated_at"]
        assert payload["legal_consent"]["accepted"] is True
        assert payload["legal_consent"]["ai_data_consent"] is True
        assert len(payload["content_reports"]) == 1
        assert payload["content_reports"][0]["reason"] == "other"

        isolated = client.get("/api/v1/account/export", headers=other)
        assert isolated.status_code == 200
        assert isolated.json()["profile"] is None
        assert isolated.json()["conversation"]["messages"] == []
        assert client.get("/api/v1/account/export").status_code == 401


def test_rejects_missing_token():
    with TestClient(app) as client:
        assert client.get("/api/v1/profile").status_code == 401


def test_release_readiness_fails_closed_and_responses_are_traceable():
    production = Settings(
        app_env="production",
        supabase_url="https://project.supabase.co",
        supabase_service_role_key="service-role-secret-value",
        ai_provider="openai",
        openai_api_key="sk-production-secret-value",
        openai_model="gpt-5.6-luna",
        allow_demo_auth=False,
        allowed_origins="https://app.haidongqing.example",
        session_signing_key="x" * 48,
        wechat_miniprogram_app_id="wx1234567890",
        wechat_miniprogram_app_secret="wechat-secret",
        legal_operator_name="测试运营主体",
        legal_contact_email="privacy@example.com",
        operations_api_key="o" * 48,
    )
    assert production.production_configuration_errors() == []
    assert len(build_safety_identifier("internal-user-id")) == 64
    assert build_safety_identifier("internal-user-id") == build_safety_identifier("internal-user-id")
    deletion_page = render_account_deletion_page(production)
    assert "mailto:privacy@example.com" in deletion_page
    assert "15 个工作日" in deletion_page

    with TestClient(app) as client:
        health = client.get("/health", headers={"X-Request-ID": "release-check-1"})
        assert health.status_code == 200
        assert health.headers["x-request-id"] == "release-check-1"
        assert health.headers["x-content-type-options"] == "nosniff"
        assert health.headers["x-frame-options"] == "DENY"
        policies = client.get("/api/v1/legal/policies")
        assert policies.headers["cache-control"] == "no-store"
        ready = client.get("/ready")
        assert ready.status_code == 503
        assert ready.json()["status"] == "not_ready"
        assert ready.json()["checks"]["data_store"] is True
        assert "OPENAI_API_KEY" in " ".join(ready.json()["errors"])


def test_release_readiness_fails_when_data_store_is_unavailable():
    class UnavailableRepository:
        async def check_connection(self):
            raise ConnectionError("database unavailable")

    app.dependency_overrides[get_repository] = lambda: UnavailableRepository()
    try:
        with TestClient(app) as client:
            ready = client.get("/ready")
            assert ready.status_code == 503
            assert ready.json()["checks"]["data_store"] is False
            assert "数据存储当前无法访问" in ready.json()["errors"]
    finally:
        app.dependency_overrides.pop(get_repository, None)


def test_release_readiness_identifies_an_outdated_data_store_schema():
    class OutdatedRepository:
        async def check_connection(self):
            raise RepositorySchemaError("missing migration")

    app.dependency_overrides[get_repository] = lambda: OutdatedRepository()
    try:
        with TestClient(app) as client:
            ready = client.get("/ready")
            assert ready.status_code == 503
            assert ready.json()["checks"]["data_store"] is False
            assert "数据存储 Migration 未更新到当前版本" in ready.json()["errors"]
            assert "missing migration" not in ready.text
    finally:
        app.dependency_overrides.pop(get_repository, None)


def test_public_legal_pages_are_accessible_and_safe_before_release():
    with TestClient(app) as client:
        privacy = client.get("/legal/privacy")
        assert privacy.status_code == 200
        assert privacy.headers["content-type"].startswith("text/html")
        assert privacy.headers["x-content-type-options"] == "nosniff"
        assert privacy.headers["content-security-policy"].startswith("default-src 'none'")
        assert privacy.headers["x-robots-tag"] == "noindex, nofollow"
        assert "隐私政策与用户规则" in privacy.text
        assert "保存与删除" in privacy.text
        assert "正式运营主体或隐私邮箱尚未配置" in privacy.text

        deletion = client.get("/legal/account-deletion")
        assert deletion.status_code == 200
        assert "账号与数据删除" in deletion.text
        assert "永久注销账号" in deletion.text
        assert "隐私联系邮箱尚未配置" in deletion.text


def test_v042_admission_coverage_endpoint_reports_basic_coverage_and_real_gaps():
    headers = {"Authorization": "Bearer demo:demo-coverage-audit"}
    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/coverage", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total_provinces"] == 31
        assert payload["basic_covered_provinces"] == 31
        assert payload["history_provinces"] == 29
        assert payload["score_line_provinces"] == 5
        assert payload["rank_table_provinces"] == 2
        assert payload["admission_plan_provinces"] == 0
        assert payload["official_recommendation_ready_provinces"] == 0
        assert len(payload["provinces"]) == 31
        assert client.get("/api/v1/admissions/coverage").status_code == 401


def test_v043_rank_table_endpoint_returns_verified_zhejiang_and_shandong_rows():
    headers = {"Authorization": "Bearer demo:demo-rank-table"}
    with TestClient(app) as client:
        zhejiang = client.get("/api/v1/admissions/rank-table?province_code=ZJ&admission_year=2026&score=693", headers=headers)
        assert zhejiang.status_code == 200
        assert zhejiang.json()["entries"][0]["cumulative_count"] == 392
        assert zhejiang.json()["sources"][0]["file_sha256"] == "7097b4da1ecd5f9d378c1a8aad25b0e832acaa8d6a624309716277e50a9f924d"
        shandong = client.get("/api/v1/admissions/rank-table?province_code=SD&admission_year=2026&score=697", headers=headers)
        assert shandong.status_code == 200
        assert shandong.json()["entries"][0]["cumulative_count"] == 56
        assert client.get("/api/v1/admissions/rank-table?province_code=ZJ").status_code == 401


def test_v02_goal_loop():
    headers = {"Authorization": "Bearer demo:demo-goal-loop"}
    with TestClient(app) as client:
        assert client.put("/api/v1/profile", headers=headers, json={"nickname": "小青", "grade": "高二", "daily_study_minutes": 90, "target_university": "浙江大学"}).status_code == 200
        exams = [
            ("三月月考", "2026-03-01", 90, 110),
            ("四月月考", "2026-04-01", 99, 115),
            ("五月月考", "2026-05-01", 105, 118),
        ]
        for name, exam_date, math_score, english_score in exams:
            response = client.post("/api/v1/exams", headers=headers, json={"exam_name": name, "exam_date": exam_date, "total_score": math_score + english_score, "rank": 50, "total_students": 600, "subjects": [{"subject": "数学", "score": math_score, "full_score": 150}, {"subject": "英语", "score": english_score, "full_score": 150}]})
            assert response.status_code == 201
        goal = {"title": "冲刺浙江大学", "target_university": "浙江大学", "target_major": "计算机科学", "target_total_score": 650, "target_rank": 30, "subject_targets": [{"subject": "数学", "target_score": 127.5, "full_score": 150}, {"subject": "英语", "target_score": 120, "full_score": 150}]}
        assert client.put("/api/v1/learning-goal", headers=headers, json=goal).status_code == 200
        dashboard = client.get("/api/v1/learning/dashboard", headers=headers)
        assert dashboard.status_code == 200
        assert dashboard.json()["gaps"][0]["subject"] == "数学"
        assert dashboard.json()["gaps"][0]["current_rate"] == 66.8
        plan = client.post("/api/v1/learning/plan", headers=headers, json={}).json()
        assert len(plan) == 14
        assert all(task["knowledge_point"] and task["content"] for task in plan)
        assert all("轮换建议" in task["source_reason"] for task in plan)
        today_task = next(task for task in plan if task["scheduled_date"] == str(__import__("datetime").date.today()))
        edited = client.patch(f"/api/v1/study-tasks/{today_task['id']}", headers=headers, json={"knowledge_point": "函数单调性", "title": "数学 · 函数单调性", "content": "复盘错因，完成 3 道同类题。", "estimated_minutes": 35})
        assert edited.status_code == 200
        assert edited.json()["knowledge_point"] == "函数单调性"
        assert edited.json()["estimated_minutes"] == 35
        assert edited.json()["status"] == "pending"
        assert client.patch(f"/api/v1/study-tasks/{today_task['id']}", headers=headers, json={}).status_code == 422
        assert client.patch(f"/api/v1/study-tasks/{today_task['id']}", headers=headers, json={"status": None}).status_code == 422
        other = {"Authorization": "Bearer demo:demo-other-goal"}
        assert client.patch(f"/api/v1/study-tasks/{today_task['id']}", headers=other, json={"status": "completed"}).status_code == 404
        updated = client.patch(f"/api/v1/study-tasks/{today_task['id']}", headers=headers, json={"status": "completed", "actual_minutes": today_task["estimated_minutes"], "result_note": "完成"})
        assert updated.status_code == 200
        refreshed = client.get("/api/v1/learning/dashboard", headers=headers).json()
        assert refreshed["task_completion_rate"] > 0
        assert refreshed["goal_achievement_index"] > 0
        review = client.post("/api/v1/learning/review", headers=headers)
        assert review.status_code == 200
        assert "任务完成率" in review.json()["summary"]
        reviews = client.get("/api/v1/learning/reviews", headers=headers)
        assert reviews.status_code == 200
        assert len(reviews.json()) == 1
        assert reviews.json()[0]["week_start"] == review.json()["week_start"]
        assert reviews.json()[0]["created_at"]
        assert client.post("/api/v1/learning/review", headers=headers).status_code == 200
        assert len(client.get("/api/v1/learning/reviews", headers=headers).json()) == 1
        assert client.get("/api/v1/exams", headers=other).json() == []
        assert client.get("/api/v1/learning/reviews", headers=other).json() == []
        assert client.get("/api/v1/learning/reviews").status_code == 401


def test_v03_learning_memory_and_controls():
    headers = {"Authorization": "Bearer demo:demo-memory"}
    other = {"Authorization": "Bearer demo:demo-memory-other"}
    with TestClient(app) as client:
        accept_ai_consent(client, headers)
        assert client.put("/api/v1/profile", headers=headers, json={"nickname": "小忆", "grade": "高二", "weakest_subject": "数学"}).status_code == 200
        initial = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert initial == {"enabled": True, "conversation_summary": None, "memories": []}

        response = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "请记住，我学习数学时更喜欢先看例题再自己练习。"})
        assert response.status_code == 200
        memory = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert len(memory["memories"]) == 1
        assert memory["memories"][0]["memory_type"] == "learning_preference"
        assert memory["memories"][0]["subject"] == "数学"

        personalized = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "数学这一科应该怎么复习？"})
        assert personalized.status_code == 200
        assert "我还记得" in personalized.json()["message"]["content"]

        disabled = client.put("/api/v1/tutor/memory/settings", headers=headers, json={"enabled": False}).json()
        assert disabled["enabled"] is False
        client.post("/api/v1/tutor/chat", headers=headers, json={"message": "请记住，我每天晚上背英语。"})
        unchanged = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert len(unchanged["memories"]) == 1
        assert client.get("/api/v1/tutor/memory", headers=other).json()["memories"] == []

        memory_id = unchanged["memories"][0]["id"]
        assert client.delete(f"/api/v1/tutor/memory/{memory_id}", headers=headers).status_code == 204
        assert client.get("/api/v1/tutor/memory", headers=headers).json()["memories"] == []


def test_v03_rolling_summary_batches_messages():
    headers = {"Authorization": "Bearer demo:demo-summary"}
    with TestClient(app) as client:
        accept_ai_consent(client, headers)
        assert client.put("/api/v1/profile", headers=headers, json={"nickname": "小结", "grade": "高一"}).status_code == 200
        for index in range(6):
            response = client.post("/api/v1/tutor/chat", headers=headers, json={"message": f"这是第{index + 1}次学习复盘。"})
            assert response.status_code == 200
        overview = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert overview["conversation_summary"]
        assert "第6次学习复盘" in overview["conversation_summary"]
        assert client.delete("/api/v1/tutor/memory", headers=headers).status_code == 204
        cleared = client.get("/api/v1/tutor/memory", headers=headers).json()
        assert cleared["conversation_summary"] is None


def test_v04_account_identity_and_server_side_ai_quota():
    headers = {"Authorization": "Bearer demo:demo-multiplatform"}
    with TestClient(app) as client:
        accept_ai_consent(client, headers)
        account = client.get("/api/v1/account", headers=headers)
        assert account.status_code == 200
        assert account.json()["user_id"] == "demo-multiplatform"
        assert account.json()["identities"][0]["provider"] == "demo"
        assert account.json()["entitlement"]["ai_messages_used_today"] == 0

        assert client.put("/api/v1/profile", headers=headers, json={"nickname": "双端学生", "grade": "高二"}).status_code == 200
        assert client.post("/api/v1/tutor/chat", headers=headers, json={"message": "今天先学什么？"}).status_code == 200
        assert client.get("/api/v1/account", headers=headers).json()["entitlement"]["ai_messages_used_today"] == 1

        db = sqlite3.connect(os.environ["DATABASE_PATH"])
        try:
            db.execute("UPDATE entitlements SET ai_daily_message_limit=1 WHERE user_id=?", ("demo-multiplatform",))
            db.commit()
        finally:
            db.close()
        limited = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "再给我一个建议。"})
        assert limited.status_code == 403
        assert "次数已用完" in limited.json()["detail"]


def test_v044_ai_token_usage_is_accumulated_and_exposed():
    repository = get_repository()
    user_id = asyncio.run(repository.resolve_identity("demo", "demo-token-ledger"))
    first = asyncio.run(repository.record_ai_usage(user_id, 1200, 300, 420, 96))
    second = asyncio.run(repository.record_ai_usage(user_id, 800, 200, 280, 64))

    assert first.ai_input_tokens_today == 420
    assert first.ai_output_tokens_today == 96
    assert second.ai_messages_used_today == 2
    assert second.ai_input_tokens_today == 700
    assert second.ai_output_tokens_today == 160

    with TestClient(app) as client:
        account = client.get("/api/v1/account", headers={"Authorization": "Bearer demo:demo-token-ledger"})
        assert account.status_code == 200
        assert account.json()["entitlement"]["ai_input_tokens_today"] == 700
        assert account.json()["entitlement"]["ai_output_tokens_today"] == 160


def test_v044_tutor_records_provider_token_usage():
    class UsageProvider(MockProvider):
        async def generate_response_with_usage(self, *_args, **_kwargs):
            return AITextResponse("这是带精确用量的回答。", AIUsage(input_tokens=512, output_tokens=73))

    headers = {"Authorization": "Bearer demo:demo-provider-token-usage"}
    app.dependency_overrides[get_tutor_service] = lambda: TutorService(get_repository(), UsageProvider())
    try:
        with TestClient(app) as client:
            accept_ai_consent(client, headers)
            assert client.put("/api/v1/profile", headers=headers, json={"nickname": "用量测试"}).status_code == 200
            response = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "帮我安排今天的学习。"})
            assert response.status_code == 200
            entitlement = client.get("/api/v1/account", headers=headers).json()["entitlement"]
            assert entitlement["ai_input_tokens_today"] == 512
            assert entitlement["ai_output_tokens_today"] == 73
    finally:
        app.dependency_overrides.pop(get_tutor_service, None)


def test_v044_tutor_timeout_is_retryable_without_consuming_quota_or_saving_messages():
    class TimeoutProvider(MockProvider):
        async def generate_response_with_usage(self, *_args, **_kwargs):
            request = httpx.Request("POST", "https://provider.example/responses")
            raise httpx.ReadTimeout("provider timed out", request=request)

    headers = {"Authorization": "Bearer demo:demo-provider-timeout"}
    app.dependency_overrides[get_tutor_service] = lambda: TutorService(get_repository(), TimeoutProvider())
    try:
        with TestClient(app) as client:
            accept_ai_consent(client, headers)
            assert client.put("/api/v1/profile", headers=headers, json={"nickname": "超时测试"}).status_code == 200
            response = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "帮我安排学习"})

            assert response.status_code == 504
            assert response.headers["retry-after"] == "5"
            assert "未扣除应用内次数" in response.json()["detail"]
            assert response.headers["x-request-id"]
            assert client.get("/api/v1/account", headers=headers).json()["entitlement"]["ai_messages_used_today"] == 0
            assert client.get("/api/v1/tutor/conversation", headers=headers).json()["messages"] == []
    finally:
        app.dependency_overrides.pop(get_tutor_service, None)


def test_v044_tutor_rate_limit_is_retryable_and_clamps_untrusted_retry_after():
    class RateLimitedProvider(MockProvider):
        async def generate_response_with_usage(self, *_args, **_kwargs):
            request = httpx.Request("POST", "https://provider.example/responses")
            response = httpx.Response(429, request=request, headers={"Retry-After": "9999"})
            raise httpx.HTTPStatusError("rate limited", request=request, response=response)

    headers = {"Authorization": "Bearer demo:demo-provider-rate-limit"}
    app.dependency_overrides[get_tutor_service] = lambda: TutorService(get_repository(), RateLimitedProvider())
    try:
        with TestClient(app) as client:
            accept_ai_consent(client, headers)
            assert client.put("/api/v1/profile", headers=headers, json={"nickname": "限流测试"}).status_code == 200
            response = client.post("/api/v1/tutor/chat", headers=headers, json={"message": "帮我安排学习"})

            assert response.status_code == 503
            assert response.headers["retry-after"] == "120"
            assert "未扣除应用内次数" in response.json()["detail"]
            assert client.get("/api/v1/account", headers=headers).json()["entitlement"]["ai_messages_used_today"] == 0
            assert client.get("/api/v1/tutor/conversation", headers=headers).json()["messages"] == []
    finally:
        app.dependency_overrides.pop(get_tutor_service, None)


def test_v04_wechat_login_requires_server_credentials():
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/wechat", json={"code": "temporary-code"})
        assert response.status_code == 503


def test_v04_app_to_miniprogram_account_link_merges_data_and_rotates_session():
    app_headers = {"Authorization": "Bearer demo:demo-link-target"}
    repository = get_repository()
    source_user_id = asyncio.run(repository.resolve_identity("wechat_miniprogram", "openid-link-source"))
    old_mini_token = issue_session_token("openid-link-source", "wechat_miniprogram", get_settings())
    mini_headers = {"Authorization": f"Bearer {old_mini_token}"}

    with TestClient(app) as client:
        accept_ai_consent(client, mini_headers)
        assert client.put("/api/v1/profile", headers=app_headers, json={
            "nickname": "APP学生", "target_university": "浙江大学",
        }).status_code == 200
        assert client.put("/api/v1/profile", headers=mini_headers, json={
            "nickname": "小程序学生", "grade": "高一", "weakest_subject": "英语",
        }).status_code == 200
        assert client.post("/api/v1/exams", headers=mini_headers, json={
            "exam_name": "小程序月考", "exam_date": "2026-08-01", "total_score": 110,
            "subjects": [{"subject": "英语", "score": 110, "full_score": 150}],
        }).status_code == 201
        chat = client.post("/api/v1/tutor/chat", headers=mini_headers, json={
            "message": "请记住，我背英语时更喜欢先听后读。",
        })
        assert chat.status_code == 200
        assert client.post("/api/v1/tutor/reports", headers=mini_headers, json={
            "message_id": chat.json()["message"]["id"], "reason": "other",
        }).status_code == 201

        asyncio.run(repository.record_ai_usage("demo-link-target", 100, 20, 100, 30))
        db = sqlite3.connect(os.environ["DATABASE_PATH"])
        try:
            db.execute("UPDATE ai_usage_daily SET input_tokens=200,output_tokens=40 WHERE user_id=?", (source_user_id,))
            db.commit()
        finally:
            db.close()

        link = client.post("/api/v1/account/link-code", headers=app_headers)
        assert link.status_code == 201
        code = link.json()["code"]
        claimed = client.post("/api/v1/account/link-code/claim", headers=mini_headers, json={"code": code})
        assert claimed.status_code == 200
        assert claimed.json()["user"]["id"] == "demo-link-target"
        new_headers = {"Authorization": f"Bearer {claimed.json()['access_token']}"}

        merged_profile = client.get("/api/v1/profile", headers=new_headers).json()
        assert merged_profile["nickname"] == "APP学生"
        assert merged_profile["grade"] == "高一"
        assert merged_profile["weakest_subject"] == "英语"
        assert client.get("/api/v1/exams", headers=app_headers).json()[0]["exam_name"] == "小程序月考"
        assert len(client.get("/api/v1/tutor/conversation", headers=app_headers).json()["messages"]) == 2
        assert len(client.get("/api/v1/account/export", headers=app_headers).json()["content_reports"]) == 1
        providers = {item["provider"] for item in client.get("/api/v1/account", headers=new_headers).json()["identities"]}
        assert providers == {"demo", "wechat_miniprogram"}
        merged_entitlement = client.get("/api/v1/account", headers=new_headers).json()["entitlement"]
        assert merged_entitlement["ai_input_tokens_today"] == 300
        assert merged_entitlement["ai_output_tokens_today"] == 70

        # 旧小程序 Token 仍按 openid 解析，因此会自动落到合并后的统一账号，不会复活来源账号。
        assert client.get("/api/v1/account", headers=mini_headers).json()["user_id"] == "demo-link-target"
        assert client.post("/api/v1/account/link-code/claim", headers=mini_headers, json={"code": code}).status_code == 404
        db = sqlite3.connect(os.environ["DATABASE_PATH"])
        try:
            assert db.execute("SELECT 1 FROM app_users WHERE id=?", (source_user_id,)).fetchone() is None
            assert db.execute("SELECT count(*) FROM content_reports WHERE user_id=?", ("demo-link-target",)).fetchone()[0] == 1
        finally:
            db.close()


def test_v04_account_link_rejects_expired_code():
    app_headers = {"Authorization": "Bearer demo:demo-expired-target"}
    repository = get_repository()
    asyncio.run(repository.resolve_identity("wechat_miniprogram", "openid-expired-source"))
    mini_token = issue_session_token("openid-expired-source", "wechat_miniprogram", get_settings())
    mini_headers = {"Authorization": f"Bearer {mini_token}"}
    with TestClient(app) as client:
        link = client.post("/api/v1/account/link-code", headers=app_headers)
        assert link.status_code == 201
        db = sqlite3.connect(os.environ["DATABASE_PATH"])
        try:
            db.execute("UPDATE account_link_codes SET expires_at='2000-01-01T00:00:00+00:00' WHERE target_user_id=?", ("demo-expired-target",))
            db.commit()
        finally:
            db.close()
        response = client.post("/api/v1/account/link-code/claim", headers=mini_headers, json={"code": link.json()["code"]})
        assert response.status_code == 404


def test_v044_account_deletion_requires_confirmation_and_removes_linked_user_data():
    app_headers = {"Authorization": "Bearer demo:demo-delete-target"}
    other_headers = {"Authorization": "Bearer demo:demo-delete-other"}
    repository = get_repository()
    asyncio.run(repository.resolve_identity("wechat_miniprogram", "openid-delete-source"))
    mini_token = issue_session_token("openid-delete-source", "wechat_miniprogram", get_settings())
    mini_headers = {"Authorization": f"Bearer {mini_token}"}

    with TestClient(app) as client:
        accept_ai_consent(client, app_headers, age_group="minor_14_plus")
        assert client.put("/api/v1/profile", headers=app_headers, json={
            "nickname": "待注销学生", "grade": "高二", "weakest_subject": "数学",
        }).status_code == 200
        assert client.post("/api/v1/exams", headers=app_headers, json={
            "exam_name": "注销前月考", "exam_date": "2026-09-01", "total_score": 120,
            "subjects": [{"subject": "数学", "score": 120, "full_score": 150}],
        }).status_code == 201
        assert client.put("/api/v1/learning-goal", headers=app_headers, json={
            "title": "注销前目标", "subject_targets": [
                {"subject": "数学", "target_score": 135, "full_score": 150},
            ],
        }).status_code == 200
        assert client.post("/api/v1/learning/plan", headers=app_headers, json={}).status_code == 200
        assert client.post("/api/v1/tutor/chat", headers=app_headers, json={
            "message": "请记住，我喜欢先看例题。",
        }).status_code == 200
        assert client.put("/api/v1/legal/consent", headers=app_headers, json={
            "policy_version": app_settings.legal_policy_version,
            "age_group": "minor_14_plus",
            "guardian_confirmed": False,
            "ai_data_consent": True,
            "accepted_documents": ["terms", "privacy", "minor_protection", "ai_notice"],
        }).status_code == 200
        assert client.put("/api/v1/profile", headers=other_headers, json={
            "nickname": "保留账号", "grade": "高一",
        }).status_code == 200

        link = client.post("/api/v1/account/link-code", headers=app_headers)
        claimed = client.post(
            "/api/v1/account/link-code/claim", headers=mini_headers,
            json={"code": link.json()["code"]},
        )
        assert claimed.status_code == 200
        linked_headers = {"Authorization": f"Bearer {claimed.json()['access_token']}"}

        rejected = client.request(
            "DELETE", "/api/v1/account", headers=linked_headers,
            json={"confirmation": "错误确认"},
        )
        assert rejected.status_code == 422
        assert client.get("/api/v1/profile", headers=linked_headers).status_code == 200

        deleted = client.request(
            "DELETE", "/api/v1/account", headers=linked_headers,
            json={"confirmation": "DELETE"},
        )
        assert deleted.status_code == 204
        # A stateless WeChat token issued before deletion must not recreate the account.
        assert client.get("/api/v1/account", headers=linked_headers).status_code == 401
        assert client.get("/api/v1/profile", headers=other_headers).json()["nickname"] == "保留账号"

    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        for table, column in (
            ("app_users", "id"), ("account_identities", "user_id"),
            ("entitlements", "user_id"), ("ai_usage_daily", "user_id"),
            ("profiles", "user_id"), ("exams", "user_id"),
            ("goals", "user_id"), ("study_tasks", "user_id"),
            ("weekly_reviews", "user_id"), ("conversations", "user_id"),
            ("student_memories", "user_id"), ("conversation_summaries", "user_id"),
            ("legal_consents", "user_id"), ("content_reports", "user_id"),
        ):
            assert db.execute(
                f"SELECT count(*) FROM {table} WHERE {column}=?", ("demo-delete-target",),
            ).fetchone()[0] == 0
        assert db.execute(
            "SELECT count(*) FROM account_identities WHERE provider_subject=?",
            ("openid-delete-source",),
        ).fetchone()[0] == 0
    finally:
        db.close()


def test_v044_legal_policies_and_versioned_minor_consent():
    headers = {"Authorization": "Bearer demo:demo-legal-consent"}
    adult_headers = {"Authorization": "Bearer demo:demo-ai-consent"}
    accepted_documents = ["terms", "privacy", "minor_protection", "ai_notice"]
    with TestClient(app) as client:
        policies = client.get("/api/v1/legal/policies")
        assert policies.status_code == 200
        bundle = policies.json()
        assert bundle["production_ready"] is False
        assert bundle["operator_name"] == "待配置运营主体"
        assert bundle["ai_enabled"] is True
        assert bundle["ai_provider_name"] == "OpenAI"
        assert {document["key"] for document in bundle["documents"]} == set(accepted_documents)
        assert all(document["version"] == app_settings.legal_policy_version for document in bundle["documents"])

        initial = client.get("/api/v1/legal/consent", headers=headers)
        assert initial.status_code == 200
        assert initial.json()["accepted"] is False
        assert initial.json()["ai_data_consent"] is False
        assert initial.json()["requires_renewal"] is True
        initial_status = client.get("/api/v1/tutor/status", headers=headers)
        assert initial_status.status_code == 200
        assert initial_status.json()["available"] is False
        assert initial_status.json()["can_request_consent"] is True
        assert client.post("/api/v1/tutor/chat", headers=headers, json={"message": "绕过页面调用"}).status_code == 403

        outdated = client.put("/api/v1/legal/consent", headers=headers, json={
            "policy_version": "outdated",
            "age_group": "adult",
            "accepted_documents": accepted_documents,
        })
        assert outdated.status_code == 409

        missing_guardian = client.put("/api/v1/legal/consent", headers=headers, json={
            "policy_version": app_settings.legal_policy_version,
            "age_group": "minor_under_14",
            "guardian_confirmed": False,
            "accepted_documents": accepted_documents,
        })
        assert missing_guardian.status_code == 422

        under_14_ai = client.put("/api/v1/legal/consent", headers=headers, json={
            "policy_version": app_settings.legal_policy_version,
            "age_group": "minor_under_14",
            "guardian_confirmed": True,
            "ai_data_consent": True,
            "accepted_documents": accepted_documents,
        })
        assert under_14_ai.status_code == 422

        accepted = client.put("/api/v1/legal/consent", headers=headers, json={
            "policy_version": app_settings.legal_policy_version,
            "age_group": "minor_under_14",
            "guardian_confirmed": True,
            "ai_data_consent": False,
            "accepted_documents": accepted_documents,
        })
        assert accepted.status_code == 200
        assert accepted.json()["accepted"] is True
        assert accepted.json()["guardian_confirmed"] is True
        assert accepted.json()["ai_data_consent"] is False
        assert accepted.json()["requires_renewal"] is False
        minor_status = client.get("/api/v1/tutor/status", headers=headers).json()
        assert minor_status["available"] is False
        assert minor_status["can_request_consent"] is False
        assert "未满14周岁" in minor_status["reason"]

        adult_without_ai = client.put("/api/v1/legal/consent", headers=adult_headers, json={
            "policy_version": app_settings.legal_policy_version,
            "age_group": "adult",
            "guardian_confirmed": False,
            "ai_data_consent": False,
            "accepted_documents": accepted_documents,
        })
        assert adult_without_ai.status_code == 200
        assert client.get("/api/v1/tutor/status", headers=adult_headers).json()["available"] is False
        assert client.post("/api/v1/tutor/chat", headers=adult_headers, json={"message": "尚未单独授权"}).status_code == 403

        adult_with_ai = accept_ai_consent(client, adult_headers)
        assert adult_with_ai.json()["ai_data_consent_at"]
        available = client.get("/api/v1/tutor/status", headers=adult_headers).json()
        assert available["available"] is True
        assert available["consent_required"] is False
        assert client.get("/api/v1/legal/consent").status_code == 401


def test_v044_ai_kill_switch_preserves_non_ai_features():
    headers = {"Authorization": "Bearer demo:demo-ai-kill-switch"}
    previous = app_settings.ai_enabled
    try:
        app_settings.ai_enabled = False
        with TestClient(app) as client:
            tutor_status = client.get("/api/v1/tutor/status", headers=headers)
            assert tutor_status.status_code == 200
            assert tutor_status.json()["enabled"] is False
            assert tutor_status.json()["available"] is False
            assert client.post("/api/v1/tutor/chat", headers=headers, json={"message": "测试停用"}).status_code == 503
            assert client.get("/api/v1/admissions/provinces", headers=headers).status_code == 200
    finally:
        app_settings.ai_enabled = previous


def test_v044_content_report_operations_and_user_visible_resolution():
    user_headers = {"Authorization": "Bearer demo:demo-report-resolution"}
    other_headers = {"Authorization": "Bearer demo:demo-report-resolution-other"}
    operations_key = "operations-test-key-1234567890abcdef"
    operations_headers = {"X-Operations-Key": operations_key}
    previous = app_settings.operations_api_key
    try:
        app_settings.operations_api_key = operations_key
        with TestClient(app) as client:
            accept_ai_consent(client, user_headers)
            assert client.put("/api/v1/profile", headers=user_headers, json={"nickname": "反馈学生", "grade": "高二"}).status_code == 200
            chat = client.post("/api/v1/tutor/chat", headers=user_headers, json={"message": "给我一个复习建议"})
            assert chat.status_code == 200
            report = client.post("/api/v1/tutor/reports", headers=user_headers, json={
                "message_id": chat.json()["message"]["id"], "reason": "inaccurate", "detail": "建议与当前进度不符",
            })
            assert report.status_code == 201
            report_id = report.json()["id"]

            assert client.get("/api/v1/operations/content-reports?status=pending").status_code == 401
            assert client.get("/api/v1/operations/content-reports?status=pending", headers={"X-Operations-Key": "wrong"}).status_code == 401
            queue = client.get("/api/v1/operations/content-reports?status=pending", headers=operations_headers)
            assert queue.status_code == 200
            queued = next(item for item in queue.json() if item["id"] == report_id)
            assert queued["reported_content"] == chat.json()["message"]["content"]
            assert queued["user_id"] == "demo-report-resolution"

            missing_message = client.patch(
                f"/api/v1/operations/content-reports/{report_id}", headers=operations_headers,
                json={"status": "resolved"},
            )
            assert missing_message.status_code == 422
            reviewed = client.patch(
                f"/api/v1/operations/content-reports/{report_id}", headers=operations_headers,
                json={"status": "reviewed", "resolution_message": "我们正在核对这条回答。"},
            )
            assert reviewed.status_code == 200
            assert reviewed.json()["reviewed_at"]
            assert reviewed.json()["resolved_at"] is None

            resolved = client.patch(
                f"/api/v1/operations/content-reports/{report_id}", headers=operations_headers,
                json={"status": "resolved", "resolution_message": "已核实并调整相关回答策略，感谢反馈。"},
            )
            assert resolved.status_code == 200
            assert resolved.json()["resolved_at"]
            own_reports = client.get("/api/v1/tutor/reports", headers=user_headers)
            assert own_reports.status_code == 200
            assert own_reports.json()[0]["resolution_message"] == "已核实并调整相关回答策略，感谢反馈。"
            assert client.get("/api/v1/tutor/reports", headers=other_headers).json() == []
            assert client.get("/api/v1/tutor/reports").status_code == 401
            assert client.patch(
                f"/api/v1/operations/content-reports/{report_id}", headers=operations_headers,
                json={"status": "reviewed"},
            ).status_code == 409

            reopened = client.post("/api/v1/tutor/reports", headers=user_headers, json={
                "message_id": chat.json()["message"]["id"], "reason": "other",
            })
            assert reopened.status_code == 201
            assert reopened.json()["id"] == report_id
            assert reopened.json()["status"] == "pending"
            assert reopened.json()["resolution_message"] is None
            assert reopened.json()["reviewed_at"] is None
    finally:
        app_settings.operations_api_key = previous


def test_v044_runtime_metrics_require_operations_key_and_report_request_health():
    operations_key = "runtime-metrics-test-key-1234567890"
    previous = app_settings.operations_api_key
    try:
        app_settings.operations_api_key = operations_key
        with TestClient(app) as client:
            assert client.get("/api/v1/operations/runtime").status_code == 401
            response = client.get(
                "/api/v1/operations/runtime",
                headers={"X-Operations-Key": operations_key},
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["app_version"] == "0.44.0"
        assert payload["environment"] == app_settings.app_env
        assert payload["uptime_seconds"] >= 0
        assert payload["active_requests"] >= 1
        assert payload["total_requests"] >= 1
        assert payload["responses_4xx"] >= 1
        assert payload["max_duration_ms"] >= payload["average_duration_ms"] >= 0
        assert "request_id" not in payload
        assert "path" not in payload
    finally:
        app_settings.operations_api_key = previous


def test_v05_zhejiang_admissions_pilot_filters_subjects_and_classifies_rank_bands():
    headers = {"Authorization": "Bearer demo:demo-admissions-zj"}
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers)
        assert policies.status_code == 200
        assert policies.json()[0]["code"] == "ZJ"
        assert policies.json()[0]["max_choices"] == 80

        programs = client.get(
            "/api/v1/admissions/programs?province_code=ZJ&keyword=计算机",
            headers=headers,
        )
        assert programs.status_code == 200
        assert [item["major_name"] for item in programs.json()] == ["计算机科学与技术"]
        assert programs.json()[0]["data_status"] == "demo"

        response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
            "province_code": "ZJ", "rank": 15000,
            "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
        })
        assert response.status_code == 200
        payload = response.json()
        assert set(item["category"] for item in payload["recommendations"]) == {"冲", "稳", "保"}
        assert all(item["program"]["data_status"] == "demo" for item in payload["recommendations"])
        assert all("新闻传播" not in item["program"]["major_name"] for item in payload["recommendations"])
        assert "不构成真实报考建议" in payload["data_notice"]

        no_physics = client.post("/api/v1/admissions/recommendations", headers=headers, json={
            "province_code": "ZJ", "rank": 15000,
            "selected_subjects": ["政治", "历史", "地理"], "limit": 30,
        }).json()
        assert all(
            item["program"]["requirement_mode"] != "all" or not item["program"]["required_subjects"]
            for item in no_physics["recommendations"]
        )
        assert client.post("/api/v1/admissions/recommendations", headers=headers, json={
            "province_code": "XX", "rank": 15000, "selected_subjects": ["物理"],
        }).status_code == 404


def test_v06_admissions_hub_exposes_features_and_official_content():
    headers = {"Authorization": "Bearer demo:demo-admissions-hub"}
    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/hub?province_code=ZJ", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["policy"]["code"] == "ZJ"
        assert len(payload["features"]) == 11
        coverage_feature = next(feature for feature in payload["features"] if feature["key"] == "data_coverage")
        assert coverage_feature["status"] == "active"
        assert {item["status"] for item in payload["features"]} == {"active", "official_reference", "planned"}
        assert "志愿填报" in payload["categories"]
        assert all(item["source_url"].startswith("https://") for item in payload["articles"])
        assert all(item["is_official"] for item in payload["articles"])

        filtered = client.get(
            "/api/v1/admissions/hub?province_code=ZJ&category=强基计划", headers=headers,
        )
        assert filtered.status_code == 200
        assert filtered.json()["articles"]
        assert {item["category"] for item in filtered.json()["articles"]} == {"强基计划"}
        assert client.get(
            "/api/v1/admissions/hub?province_code=ZJ&category=不存在", headers=headers,
        ).status_code == 404


def test_v07_guangdong_and_jiangsu_pilots_use_dynamic_rules_and_subject_validation():
    headers = {"Authorization": "Bearer demo:demo-three-provinces"}
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {"ZJ", "GD", "JS"}.issubset({item["code"] for item in policies})
        assert next(item for item in policies if item["code"] == "GD")["max_choices"] == 45
        assert next(item for item in policies if item["code"] == "JS")["max_choices"] == 40

        for province_code, category in (("GD", "广东"), ("JS", "江苏")):
            hub = client.get(
                f"/api/v1/admissions/hub?province_code={province_code}&category={category}", headers=headers,
            )
            assert hub.status_code == 200
            assert category in hub.json()["categories"]
            assert hub.json()["articles"]
            assert all(item["province_code"] == province_code for item in hub.json()["articles"])

            programs = client.get(
                f"/api/v1/admissions/programs?province_code={province_code}", headers=headers,
            ).json()
            assert programs
            assert all(item["choice_group_code"] for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": province_code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}
            assert all(item["program"]["province_code"] == province_code for item in response.json()["recommendations"])
            assert province_code not in response.json()["data_notice"]

        invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
            "province_code": "GD", "rank": 15000,
            "selected_subjects": ["物理", "历史", "化学"],
        })
        assert invalid.status_code == 422
        assert "二选一" in invalid.json()["detail"]


def test_v08_shandong_shanxi_henan_hebei_pilots_share_registry_and_validate_rules():
    headers = {"Authorization": "Bearer demo:demo-seven-provinces"}
    expected_choices = {"SD": 96, "SX": 45, "HA": 48, "HB": 96}
    province_categories = {"SD": "山东", "SX": "山西", "HA": "河南", "HB": "河北"}
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {"ZJ", "GD", "JS", "SD", "SX", "HA", "HB"}.issubset(
            {item["code"] for item in policies}
        )
        for code, maximum in expected_choices.items():
            assert next(item for item in policies if item["code"] == code)["max_choices"] == maximum

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={province_categories[code]}",
                headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]
            assert all(item["province_code"] == code for item in hub.json()["articles"])

            programs = client.get(
                f"/api/v1/admissions/programs?province_code={code}", headers=headers,
            ).json()
            assert len(programs) == 6
            if code in {"SX", "HA"}:
                assert all(item["choice_group_code"] for item in programs)
            else:
                assert all(item["choice_group_code"] is None for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}
            assert all(item["program"]["province_code"] == code for item in response.json()["recommendations"])

        for code in ("SX", "HA", "HB"):
            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "历史", "化学"],
            })
            assert invalid.status_code == 422
            assert "二选一" in invalid.json()["detail"]

        invalid_shandong = client.post("/api/v1/admissions/recommendations", headers=headers, json={
            "province_code": "SD", "rank": 15000,
            "selected_subjects": ["物理", "化学", "技术"],
        })
        assert invalid_shandong.status_code == 422
        assert "3门有效选考科目" in invalid_shandong.json()["detail"]


def test_v09_beijing_shanghai_tianjin_use_three_plus_three_group_rules():
    headers = {"Authorization": "Bearer demo:demo-ten-regions"}
    expected_choices = {"BJ": 30, "SH": 24, "TJ": 50}
    region_categories = {"BJ": "北京", "SH": "上海", "TJ": "天津"}
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
        }.issubset({item["code"] for item in policies})
        for code, maximum in expected_choices.items():
            policy = next(item for item in policies if item["code"] == code)
            assert policy["max_choices"] == maximum
            assert set(policy["selectable_subjects"]) == {"物理", "化学", "生物", "政治", "历史", "地理"}

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={region_categories[code]}",
                headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]
            assert all(item["province_code"] == code for item in hub.json()["articles"])

            programs = client.get(
                f"/api/v1/admissions/programs?province_code={code}", headers=headers,
            ).json()
            assert len(programs) == 6
            assert all(item["choice_group_code"] for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}
            assert all(item["program"]["province_code"] == code for item in response.json()["recommendations"])

            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "技术"],
            })
            assert invalid.status_code == 422
            assert "3门有效选考科目" in invalid.json()["detail"]


def test_v010_anhui_fujian_hubei_hunan_use_three_plus_one_plus_two_group_rules():
    headers = {"Authorization": "Bearer demo:demo-fourteen-regions"}
    expected_choices = {"AH": 45, "FJ": 50, "HU": 45, "HN": 45}
    region_categories = {"AH": "安徽", "FJ": "福建", "HU": "湖北", "HN": "湖南"}
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
            "AH", "FJ", "HU", "HN",
        }.issubset({item["code"] for item in policies})
        for code, maximum in expected_choices.items():
            policy = next(item for item in policies if item["code"] == code)
            assert policy["max_choices"] == maximum
            assert set(policy["selectable_subjects"]) == {"物理", "历史", "化学", "生物", "政治", "地理"}

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={region_categories[code]}",
                headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]
            assert all(item["province_code"] == code for item in hub.json()["articles"])

            programs = client.get(
                f"/api/v1/admissions/programs?province_code={code}", headers=headers,
            ).json()
            assert len(programs) == 6
            assert all(item["choice_group_code"] for item in programs)
            assert all(item["data_status"] == "demo" for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}
            assert all(item["program"]["province_code"] == code for item in response.json()["recommendations"])

            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "历史", "化学"],
            })
            assert invalid.status_code == 422
            assert "二选一" in invalid.json()["detail"]


def test_v011_jiangxi_liaoning_support_group_and_program_school_units():
    headers = {"Authorization": "Bearer demo:demo-sixteen-regions"}
    expected = {
        "JX": {"choices": 45, "category": "江西", "uses_groups": True},
        "LN": {"choices": 112, "category": "辽宁", "uses_groups": False},
    }
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
            "AH", "FJ", "HU", "HN", "JX", "LN",
        }.issubset({item["code"] for item in policies})
        for code, config in expected.items():
            policy = next(item for item in policies if item["code"] == code)
            assert policy["max_choices"] == config["choices"]

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={config['category']}",
                headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]

            programs = client.get(
                f"/api/v1/admissions/programs?province_code={code}", headers=headers,
            ).json()
            assert len(programs) == 6
            if config["uses_groups"]:
                assert all(item["choice_group_code"] for item in programs)
            else:
                assert all(item["choice_group_code"] is None for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}

            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "历史", "化学"],
            })
            assert invalid.status_code == 422
            assert "二选一" in invalid.json()["detail"]


def test_v012_sichuan_shaanxi_use_three_plus_one_plus_two_group_rules():
    headers = {"Authorization": "Bearer demo:demo-eighteen-regions"}
    expected = {"SC": {"choices": 45, "category": "四川"}, "SN": {"choices": 45, "category": "陕西"}}
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
            "AH", "FJ", "HU", "HN", "JX", "LN", "SC", "SN",
        }.issubset({item["code"] for item in policies})
        for code, config in expected.items():
            policy = next(item for item in policies if item["code"] == code)
            assert policy["max_choices"] == config["choices"]

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={config['category']}", headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]

            programs = client.get(f"/api/v1/admissions/programs?province_code={code}", headers=headers).json()
            assert len(programs) == 6
            assert all(item["choice_group_code"] for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}

            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "历史", "化学"],
            })
            assert invalid.status_code == 422
            assert "二选一" in invalid.json()["detail"]


def test_v013_jilin_uses_fifty_three_plus_one_plus_two_group_choices():
    headers = {"Authorization": "Bearer demo:demo-nineteen-regions"}
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
            "AH", "FJ", "HU", "HN", "JX", "LN", "SC", "SN", "JL",
        }.issubset({item["code"] for item in policies})
        policy = next(item for item in policies if item["code"] == "JL")
        assert policy["max_choices"] == 50
        assert "院校专业组" in policy["choice_unit"]

        hub = client.get(
            "/api/v1/admissions/hub?province_code=JL&category=吉林", headers=headers,
        )
        assert hub.status_code == 200
        assert hub.json()["articles"]

        programs = client.get("/api/v1/admissions/programs?province_code=JL", headers=headers).json()
        assert len(programs) == 6
        assert all(item["choice_group_code"] for item in programs)
        assert all(item["data_status"] == "demo" for item in programs)

        response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
            "province_code": "JL", "rank": 15000,
            "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
        })
        assert response.status_code == 200
        assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}

        invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
            "province_code": "JL", "rank": 15000,
            "selected_subjects": ["物理", "历史", "化学"],
        })
        assert invalid.status_code == 422
        assert "二选一" in invalid.json()["detail"]


def test_v014_heilongjiang_yunnan_guizhou_rules_and_demo_data():
    headers = {"Authorization": "Bearer demo:demo-twenty-two-regions"}
    expected = {
        "HL": {"choices": 45, "category": "黑龙江", "uses_groups": True},
        "YN": {"choices": 40, "category": "云南", "uses_groups": True},
        "GZ": {"choices": 96, "category": "贵州", "uses_groups": False},
    }
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
            "AH", "FJ", "HU", "HN", "JX", "LN", "SC", "SN", "JL", "HL", "YN", "GZ",
        }.issubset({item["code"] for item in policies})
        for code, config in expected.items():
            policy = next(item for item in policies if item["code"] == code)
            assert policy["max_choices"] == config["choices"]
            assert ("院校专业组" in policy["choice_unit"]) is config["uses_groups"]

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={config['category']}", headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]

            programs = client.get(f"/api/v1/admissions/programs?province_code={code}", headers=headers).json()
            assert len(programs) == 6
            assert all(item["data_status"] == "demo" for item in programs)
            assert all(bool(item["choice_group_code"]) is config["uses_groups"] for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}

            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "历史", "化学"],
            })
            assert invalid.status_code == 422
            assert "二选一" in invalid.json()["detail"]


def test_v015_guangxi_chongqing_group_and_direct_units():
    headers = {"Authorization": "Bearer demo:demo-twenty-four-regions"}
    expected = {
        "GX": {"choices": 40, "category": "广西", "uses_groups": True},
        "CQ": {"choices": 96, "category": "重庆", "uses_groups": False},
    }
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
            "AH", "FJ", "HU", "HN", "JX", "LN", "SC", "SN", "JL", "HL", "YN", "GZ", "GX", "CQ",
        }.issubset({item["code"] for item in policies})
        for code, config in expected.items():
            policy = next(item for item in policies if item["code"] == code)
            assert policy["max_choices"] == config["choices"]
            assert ("院校专业组" in policy["choice_unit"]) is config["uses_groups"]

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={config['category']}", headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]

            programs = client.get(f"/api/v1/admissions/programs?province_code={code}", headers=headers).json()
            assert len(programs) == 6
            assert all(item["data_status"] == "demo" for item in programs)
            assert all(bool(item["choice_group_code"]) is config["uses_groups"] for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}

            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "历史", "化学"],
            })
            assert invalid.status_code == 422
            assert "二选一" in invalid.json()["detail"]


def test_v016_hainan_gansu_qinghai_ningxia_rules_and_subject_models():
    headers = {"Authorization": "Bearer demo:demo-twenty-eight-regions"}
    expected = {
        "HI": {"choices": 30, "category": "海南", "uses_groups": True, "invalid": ["物理", "化学"]},
        "GS": {"choices": 45, "category": "甘肃", "uses_groups": True, "invalid": ["物理", "历史", "化学"]},
        "QH": {"choices": 96, "category": "青海", "uses_groups": False, "invalid": ["物理", "历史", "化学"]},
        "NX": {"choices": 45, "category": "宁夏", "uses_groups": True, "invalid": ["物理", "历史", "化学"]},
    }
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
            "AH", "FJ", "HU", "HN", "JX", "LN", "SC", "SN", "JL", "HL", "YN", "GZ", "GX", "CQ",
            "HI", "GS", "QH", "NX",
        }.issubset({item["code"] for item in policies})
        for code, config in expected.items():
            policy = next(item for item in policies if item["code"] == code)
            assert policy["max_choices"] == config["choices"]
            assert ("院校专业组" in policy["choice_unit"]) is config["uses_groups"]

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={config['category']}", headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]

            programs = client.get(f"/api/v1/admissions/programs?province_code={code}", headers=headers).json()
            assert len(programs) == 6
            assert all(item["data_status"] == "demo" for item in programs)
            assert all(bool(item["choice_group_code"]) is config["uses_groups"] for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": ["物理", "化学", "生物"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}

            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000, "selected_subjects": config["invalid"],
            })
            assert invalid.status_code == 422


def test_v017_all_mainland_regions_and_distinct_subject_models():
    headers = {"Authorization": "Bearer demo:demo-mainland-thirty-one"}
    expected = {
        "XZ": {"choices": 10, "category": "西藏", "uses_groups": False, "valid": ["理科"], "invalid": ["物理", "化学", "生物"]},
        "NM": {"choices": 60, "category": "内蒙古", "uses_groups": True, "valid": ["物理", "化学", "生物"], "invalid": ["物理", "历史", "化学"]},
        "XJ": {"choices": 18, "category": "新疆", "uses_groups": False, "valid": ["理科"], "invalid": ["物理", "化学", "生物"]},
    }
    with TestClient(app) as client:
        policies = client.get("/api/v1/admissions/provinces", headers=headers).json()
        assert {item["code"] for item in policies} == {
            "ZJ", "GD", "JS", "SD", "SX", "HA", "HB", "BJ", "SH", "TJ",
            "AH", "FJ", "HU", "HN", "JX", "LN", "SC", "SN", "JL", "HL", "YN", "GZ", "GX", "CQ",
            "HI", "GS", "QH", "NX", "XZ", "NM", "XJ",
        }
        for code, config in expected.items():
            policy = next(item for item in policies if item["code"] == code)
            assert policy["max_choices"] == config["choices"]
            assert ("院校专业组" in policy["choice_unit"]) is config["uses_groups"]

            hub = client.get(
                f"/api/v1/admissions/hub?province_code={code}&category={config['category']}", headers=headers,
            )
            assert hub.status_code == 200
            assert hub.json()["articles"]

            programs = client.get(f"/api/v1/admissions/programs?province_code={code}", headers=headers).json()
            assert len(programs) == 6
            assert all(item["data_status"] == "demo" for item in programs)
            assert all(item["university_name"].endswith("（演示）") for item in programs)
            assert all(bool(item["choice_group_code"]) is config["uses_groups"] for item in programs)

            response = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000,
                "selected_subjects": config["valid"], "limit": 30,
            })
            assert response.status_code == 200
            assert {item["category"] for item in response.json()["recommendations"]} == {"冲", "稳", "保"}

            invalid = client.post("/api/v1/admissions/recommendations", headers=headers, json={
                "province_code": code, "rank": 15000, "selected_subjects": config["invalid"],
            })
            assert invalid.status_code == 422
            assert ("文科或理科" if code in {"XZ", "XJ"} else "二选一") in invalid.json()["detail"]


def test_v018_zhejiang_official_history_keeps_sources_batches_and_unfilled_rows():
    headers = {"Authorization": "Bearer demo:demo-zhejiang-history"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("zj-test-source", "ZJ", 2026, "第一段", "浙江官方测试表", "https://www.zjzs.net/test-page", "https://www.zjzs.net/test.xls", "a" * 64, 1024, 2, "2026-09-01T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,min_score,min_rank,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("zj-test-2", "zj-test-source", "ZJ", 2026, "第一段", 2, "0001", "浙江大学", "001", "人文科学试验班", 78, 666, 5576, "official"),
                ("zj-test-3", "zj-test-source", "ZJ", 2026, "第一段", 3, "0009", "温州医科大学", "023", "预防医学", 10, 494, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=ZJ&keyword=大学", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["province_code"] == "ZJ"
        assert payload["years"] == [2026]
        assert payload["total"] == 2
        assert payload["sources"][0]["file_sha256"] == "a" * 64
        unfilled = next(item for item in payload["results"] if item["university_name"] == "温州医科大学")
        assert unfilled["min_rank"] is None
        assert "投档人数未满" in payload["notice"]


def test_v019_guangdong_official_history_keeps_subject_group_and_admitted_count():
    headers = {"Authorization": "Bearer demo:demo-guangdong-history"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("gd-test-source", "GD", 2026, "本科普通类（物理）", "广东官方测试表", "https://eea.gd.gov.cn/test-page", "https://eea.gd.gov.cn/test.pdf", "b" * 64, 2048, 1, "2026-09-01T00:00:00+00:00", "official"),
        )
        db.execute(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,admitted_count,min_score,min_rank,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("gd-test-2", "gd-test-source", "GD", 2026, "本科普通类（物理）", 2, "10001", "北京大学", "205", "物理类专业组 205", 40, 42, 690, 110, "official"),
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=GD&keyword=北京大学", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["province_code"] == "GD"
        assert payload["years"] == [2026]
        assert payload["total"] == 1
        assert payload["sources"][0]["page_url"].startswith("https://eea.gd.gov.cn/")
        result = payload["results"][0]
        assert result["batch"] == "本科普通类（物理）"
        assert result["major_code"] == "205"
        assert result["admitted_count"] == 42
        assert result["min_rank"] == 110


def test_v020_jiangsu_official_history_keeps_tie_breaker_without_rank_filtering():
    headers = {"Authorization": "Bearer demo:demo-jiangsu-history"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("js-test-source", "JS", 2026, "普通类本科批次（历史）", "江苏官方测试表", "https://www.jseea.cn/test-page", "https://www.jseea.cn/test.pdf", "c" * 64, 2048, 1, "2026-09-02T00:00:00+00:00", "official"),
        )
        db.execute(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,admitted_count,min_score,min_rank,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("js-test-2", "js-test-source", "JS", 2026, "普通类本科批次（历史）", 2, "1101", "南京大学", "03", "历史类03专业组(不限)", None, None, 640, None, "语数225；语数最高124；外语141；首选科目86；再选最高96；志愿号1", "official"),
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=JS&target_rank=15000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["province_code"] == "JS"
        assert payload["years"] == [2026]
        assert payload["total"] == 1
        result = payload["results"][0]
        assert result["university_name"] == "南京大学"
        assert result["major_code"] == "03"
        assert result["min_score"] == 640
        assert result["min_rank"] is None
        assert result["tie_breaker"].startswith("语数225")
        assert "不直接发布投档最低位次" in payload["notice"]


def test_v021_zhejiang_official_score_lines_are_traceable_and_year_filterable():
    headers = {"Authorization": "Bearer demo:demo-zhejiang-score-lines"}
    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/score-lines?province_code=ZJ", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["province_code"] == "ZJ"
        assert payload["years"] == [2026, 2025, 2024]
        assert len(payload["sources"]) == 3
        assert len(payload["lines"]) == 9
        latest = {line["line_type"]: line["score"] for line in payload["lines"] if line["admission_year"] == 2026}
        assert latest == {
            "ordinary_first_section": 494,
            "ordinary_second_section": 266,
            "special_type_control": 594,
        }
        assert payload["sources"][0]["page_url"] == "https://www.zjzs.net/art/2026/6/25/art_45_12449.html"
        assert len(payload["sources"][0]["page_sha256"]) == 64
        assert "不代表具体院校或专业的录取分数" in payload["notice"]

        filtered = client.get("/api/v1/admissions/score-lines?province_code=ZJ&admission_year=2025", headers=headers)
        assert filtered.status_code == 200
        assert filtered.json()["years"] == [2025]
        assert {line["score"] for line in filtered.json()["lines"]} == {490, 268, 592}

        unsupported = client.get("/api/v1/admissions/score-lines?province_code=GD", headers=headers)
        assert unsupported.status_code == 200
        assert unsupported.json()["lines"] == []
        assert "尚未接入" in unsupported.json()["notice"]


def test_v039_henan_and_jilin_official_score_lines_are_traceable():
    headers = {"Authorization": "Bearer demo:demo-ha-jl-score-lines"}
    with TestClient(app) as client:
        henan = client.get("/api/v1/admissions/score-lines?province_code=HA", headers=headers)
        assert henan.status_code == 200
        assert henan.json()["years"] == [2025]
        assert {line["line_type"]: line["score"] for line in henan.json()["lines"]} == {
            "ordinary_history_undergraduate": 471,
            "ordinary_physics_undergraduate": 427,
            "special_history_control": 552,
            "special_physics_control": 535,
            "ordinary_history_vocational": 185,
            "ordinary_physics_vocational": 185,
        }
        assert "不代表具体院校" in henan.json()["notice"]

        jilin = client.get("/api/v1/admissions/score-lines?province_code=JL", headers=headers)
        assert jilin.status_code == 200
        assert jilin.json()["years"] == [2026]
        assert {line["line_type"]: line["score"] for line in jilin.json()["lines"]} == {
            "ordinary_history_undergraduate": 343,
            "ordinary_physics_undergraduate": 321,
            "special_history_control": 478,
            "special_physics_control": 473,
            "ordinary_history_vocational": 160,
            "ordinary_physics_vocational": 160,
        }
        batch_feature = next(
            feature for feature in client.get("/api/v1/admissions/hub?province_code=JL", headers=headers).json()["features"]
            if feature["key"] == "batch_lines"
        )
        assert batch_feature["status"] == "active"
        assert batch_feature["category_filter"] is None


def test_v040_sichuan_official_score_lines_are_traceable():
    headers = {"Authorization": "Bearer demo:demo-sc-score-lines"}
    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/score-lines?province_code=SC", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["years"] == [2026]
        assert {line["line_type"]: line["score"] for line in payload["lines"]} == {
            "ordinary_history_undergraduate": 455,
            "ordinary_physics_undergraduate": 435,
            "special_history_control": 525,
            "special_physics_control": 519,
            "ordinary_history_vocational": 150,
            "ordinary_physics_vocational": 150,
        }
        assert payload["sources"][0]["page_url"] == "https://www.sceea.cn/Html/202606/Newsdetail_4853.html"
        assert "不代表具体院校" in payload["notice"]
        hub = client.get("/api/v1/admissions/hub?province_code=SC", headers=headers).json()
        batch_feature = next(feature for feature in hub["features"] if feature["key"] == "batch_lines")
        assert batch_feature["status"] == "active"
        assert batch_feature["category_filter"] is None


def test_v041_xizang_official_score_lines_preserve_subject_and_candidate_classes():
    headers = {"Authorization": "Bearer demo:demo-xz-score-lines"}
    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/score-lines?province_code=XZ", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["years"] == [2026]
        assert {line["line_type"]: line["score"] for line in payload["lines"]} == {
            "ordinary_literature_first_a": 330,
            "ordinary_literature_first_b": 400,
            "ordinary_literature_second_a": 294,
            "ordinary_literature_second_b": 304,
            "ordinary_literature_vocational_a": 237,
            "ordinary_literature_vocational_b": 237,
            "ordinary_science_first_a": 300,
            "ordinary_science_first_b": 400,
            "ordinary_science_second_a": 260,
            "ordinary_science_second_b": 300,
            "ordinary_science_vocational_a": 195,
            "ordinary_science_vocational_b": 195,
        }
        assert payload["sources"][0]["page_url"] == "https://lasa.xzdw.gov.cn/fbt/gsgg/202606/t20260626_680354.html"
        assert {line["note"] for line in payload["lines"]} == {
            "A类考生指区内世居两代（含两代）以上少数民族考生",
            "B类考生指汉族及区外少数民族考生",
        }
        assert "不代表具体院校" in payload["notice"]
        hub = client.get("/api/v1/admissions/hub?province_code=XZ", headers=headers).json()
        batch_feature = next(feature for feature in hub["features"] if feature["key"] == "batch_lines")
        assert batch_feature["status"] == "active"
        assert batch_feature["category_filter"] is None


def test_v022_shandong_beijing_shanghai_history_preserves_official_value_labels():
    headers = {"Authorization": "Bearer demo:demo-v022-history"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        sources = [
            ("sd-v022", "SD", "山东省教育招生考试院", "https://www.sdzk.cn/v022"),
            ("bj-v022", "BJ", "北京教育考试院", "https://www.bjeea.cn/v022"),
            ("sh-v022", "SH", "上海市教育考试院", "https://www.shmeea.edu.cn/v022"),
        ]
        for source_id, province_code, title, page_url in sources:
            db.execute(
                "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (source_id, province_code, 2026, "本科普通批", title, page_url, page_url, "d" * 64, 1024, 1, "2026-09-02T00:00:00+00:00", "official"),
            )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("sd-v022-2", "sd-v022", "SD", 2026, "本科普通批", 2, "A003", "清华大学", "01", "计算机类（选考要求：物理、化学）", None, None, None, "前50名", None, "official"),
                ("bj-v022-2", "bj-v022", "BJ", 2026, "本科普通批", 2, "1001", "北京大学", "01", "本科普通批01专业组（不限）", 688, None, None, None, "语文120；数学140", "official"),
                ("sh-v022-2", "sh-v022", "SH", 2026, "本科普通批", 2, "101", "复旦大学(01)", "01", "本科普通批01专业组", None, "580分及以上", None, None, "投档线580分及以上", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        shandong = client.get("/api/v1/admissions/history?province_code=SD&keyword=清华", headers=headers).json()
        assert shandong["results"][0]["min_rank"] is None
        assert shandong["results"][0]["min_rank_text"] == "前50名"
        assert "不作为精确位次" in shandong["notice"]

        beijing = client.get("/api/v1/admissions/history?province_code=BJ&target_rank=10000&keyword=北京大学", headers=headers).json()
        assert beijing["total"] == 1
        assert beijing["results"][0]["min_score"] == 688
        assert beijing["results"][0]["min_rank"] is None

        shanghai = client.get("/api/v1/admissions/history?province_code=SH&target_rank=10000&keyword=复旦", headers=headers).json()
        assert shanghai["total"] == 1
        assert shanghai["results"][0]["min_score"] is None
        assert shanghai["results"][0]["min_score_text"] == "580分及以上"
        assert "不公布580分及以上" in shanghai["notice"]


def test_v023_liaoning_history_preserves_no_filing_label_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v023-liaoning"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("ln-v023", "LN", 2026, "普通类本科批·历史学科类", "辽宁招生考试之窗", "https://www.lnzsks.com/v023", "https://www.lnzsks.com/v023.xlsx", "e" * 64, 1024, 2, "2026-09-03T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("ln-v023-6", "ln-v023", "LN", 2026, "普通类本科批·历史学科类", 6, "0003", "清华大学", "01", "文科试验班类", 685, None, None, None, "语数250；语数最高130", "official"),
                ("ln-v023-7", "ln-v023", "LN", 2026, "普通类本科批·历史学科类", 7, "0169", "鞍山师范学院", "1S", "地理科学(师范类)", None, "无投档考生", None, None, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=LN&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert payload["results"][0]["min_rank"] is None
        assert {item["min_score_text"] for item in payload["results"]} == {None, "无投档考生"}
        assert "同分排序项全为0" in payload["notice"]


def test_v024_hunan_history_preserves_unfilled_group_label_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v024-hunan"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("hn-v024", "HN", 2026, "本科批（普通类）", "湖南省教育考试院", "https://jyt.hunan.gov.cn/v024", "https://www.hneeb.cn/v024.zip", "f" * 64, 1024, 2, "2026-09-03T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("hn-v024-4", "hn-v024", "HN", 2026, "本科批（普通类）", 4, "1101", "北京大学", "105", "普通类(首选历史)·第105组", 661, None, None, None, "语数246；语数最高125", "official"),
                ("hn-v024-5", "hn-v024", "HN", 2026, "本科批（普通类）", 5, "8112", "香港珠海学院", "104", "普通类(首选物理)·第104组", None, "线上生源不足", None, None, "备注：只招收英语语种考生", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=HN&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert all(item["min_rank"] is None for item in payload["results"])
        assert {item["min_score_text"] for item in payload["results"]} == {None, "线上生源不足"}
        assert "投档线为空" in payload["notice"]


def test_v025_guangxi_history_preserves_unfilled_group_label_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v025-guangxi"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("gx-v025", "GX", 2026, "本科普通批", "广西招生考试院", "https://www.gxeea.cn/v025", "https://www.gxeea.cn/v025", "a" * 64, 1024, 2, "2026-09-03T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("gx-v025-3", "gx-v025", "GX", 2026, "本科普通批", 3, "10001", "北京大学", "102", "普通类(首选物理)·专业组 102", 685, None, None, None, None, "official"),
                ("gx-v025-4", "gx-v025", "GX", 2026, "本科普通批", 4, "12345", "示例大学", "101", "普通类(首选历史)·专业组 101", None, "无出档考生", None, None, "备注：专项计划", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=GX&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert all(item["min_rank"] is None for item in payload["results"])
        assert {item["min_score_text"] for item in payload["results"]} == {None, "无出档考生"}
        assert "投档最低分为空" in payload["notice"]


def test_v026_jiangxi_history_keeps_exact_rank_filter_and_partial_2026_notice():
    headers = {"Authorization": "Bearer demo:demo-v026-jiangxi"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("jx-v026", "JX", 2026, "本科缺额院校专业组首次投档（历史类、物理类）", "江西省教育考试院", "https://www.jxeea.cn/v026", "https://www.jxeea.cn/v026.xls", "b" * 64, 1024, 2, "2026-09-03T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("jx-v026-2", "jx-v026", "JX", 2026, "本科缺额院校专业组首次投档（历史类、物理类）", 2, "0004", "北京师范大学", "101", "历史类·第101组", 626, None, 10500, None, None, "official"),
                ("jx-v026-3", "jx-v026", "JX", 2026, "本科缺额院校专业组首次投档（历史类、物理类）", 3, "9003", "香港珠海学院", "501", "物理类·第501组", 412, None, 173871, None, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=JX&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 1
        assert payload["results"][0]["university_name"] == "北京师范大学"
        assert payload["results"][0]["min_rank"] == 10500
        assert "2026当前仅公布" in payload["notice"]
        assert "完整本科批名单" in payload["notice"]


def test_v027_hubei_history_preserves_tie_breaker_no_filing_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v027-hubei"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("hu-v027", "HU", 2026, "本科普通批·首选物理", "湖北省教育厅（省招办）", "https://jyt.hubei.gov.cn/v027", "https://jyt.hubei.gov.cn/v027.pdf", "2" * 64, 1024, 2, "2026-09-04T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("hu-v027-3", "hu-v027", "HU", 2026, "本科普通批·首选物理", 3, "A001", "北京大学", "07", "首选物理·北京大学第07组（再选化）", 693, None, None, None, "语数266；语数最高136", "official"),
                ("hu-v027-4", "hu-v027", "HU", 2026, "本科普通批·首选物理", 4, "C201", "武汉东湖学院", "09", "首选物理·武汉东湖学院第09组（再选不限）", None, "无出档考生", None, None, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=HU&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert all(item["min_rank"] is None for item in payload["results"])
        assert {item["min_score_text"] for item in payload["results"]} == {None, "无出档考生"}
        assert payload["results"][0]["tie_breaker"].startswith("语数266")
        assert "投档最低分为空" in payload["notice"]


def test_v044_admission_policies_expose_subject_selection_modes():
    headers = {"Authorization": "Bearer demo:demo-v044-subject-modes"}
    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/provinces", headers=headers)
        assert response.status_code == 200
        policies = {item["code"]: item for item in response.json()}
        assert len(policies) == 31
        assert policies["ZJ"]["subject_selection_mode"] == "three_plus_three"
        assert policies["GD"]["subject_selection_mode"] == "three_plus_one_plus_two"
        assert policies["XZ"]["subject_selection_mode"] == "arts_science"

        hub = client.get("/api/v1/admissions/hub?province_code=GD", headers=headers)
        assert hub.status_code == 200
        assert hub.json()["policy"]["subject_selection_mode"] == "three_plus_one_plus_two"

        recommendation = client.post("/api/v1/admissions/recommendations", headers=headers, json={
            "province_code": "GD", "rank": 15000,
            "selected_subjects": ["物理", "化学", "生物"],
        })
        assert recommendation.status_code == 200
        assert recommendation.json()["policy"]["subject_selection_mode"] == "three_plus_one_plus_two"


def test_v035_anhui_history_preserves_group_count_score_rank_and_filters_rank():
    headers = {"Authorization": "Bearer demo:demo-v035-anhui"}
    SQLiteRepository(Path(os.environ["DATABASE_PATH"]))
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "ah-v035", "AH", 2024, "普通本科批·历史类", "安徽省教育厅（考试院）",
                "https://jyt.ah.gov.cn/public/7071/40714763.html", "https://example.com/ah-v035.pdf",
                "a" * 64, 1024, 2, "2026-09-06T00:00:00+00:00", "official",
            ),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,admitted_count,min_score,min_rank,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("ah-v035-3", "ah-v035", "AH", 2024, "普通本科批·历史类", 3, "2200", "清华大学", "004", "历史类·004专业组(不限)", 5, 673, 19, "official"),
                ("ah-v035-4", "ah-v035", "AH", 2024, "普通本科批·历史类", 4, "9999", "远位次大学", "001", "历史类·001专业组(不限)", 10, 500, 15000, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/admissions/history?province_code=AH&target_rank=100",
            headers=headers,
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["years"] == [2024]
        assert payload["total"] == 1
        result = payload["results"][0]
        assert result["major_name"] == "历史类·004专业组(不限)"
        assert result["admitted_count"] == 5
        assert result["min_score"] == 673
        assert result["min_rank"] == 19
        assert "最低分名次" in payload["notice"]
        assert "2024年" in payload["notice"]


def test_v036_qinghai_history_preserves_plan_type_composite_score_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v036-qinghai"}
    SQLiteRepository(Path(os.environ["DATABASE_PATH"]))
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "qh-v036", "QH", 2024, "本科一段批次H段", "青海省教育招生考试院",
                "https://www.gaokzx.com/gk/zhiyuan/125731.html", "https://cdn.gaokzx.com/qh-v036.pdf",
                "c" * 64, 1024, 2, "2026-09-06T00:00:00+00:00", "official",
            ),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,admitted_count,min_score,min_score_text,min_rank,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("qh-v036-3", "qh-v036", "QH", 2024, "本科一段批次H段", 3, "1002", "中国人民大学", "01", "文史类·本科一段H段·普通班", 4, 608, "608.124228123", None, "最高投档成绩原值：616.123228129；最低投档成绩原值：608.124228123", "official"),
                ("qh-v036-4", "qh-v036", "QH", 2024, "本科一段批次H段", 4, "5001", "重庆大学", "07", "理工类·本科一段H段·边防军人子女预科 普通班", 1, 482, "482.101180102", None, "最高投档成绩原值：482.101180102；最低投档成绩原值：482.101180102", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/admissions/history?province_code=QH&target_rank=1",
            headers=headers,
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["years"] == [2024]
        assert payload["total"] == 2
        assert {item["major_code"] for item in payload["results"]} == {"01", "07"}
        assert {item["admitted_count"] for item in payload["results"]} == {1, 4}
        assert {item["min_score_text"] for item in payload["results"]} == {"608.124228123", "482.101180102"}
        assert all(item["min_rank"] is None for item in payload["results"])
        assert "不直接发布最低位次" in payload["notice"]
        assert "计划类型" in payload["notice"]


def test_v037_yunnan_history_preserves_admission_rounds_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v037-yunnan"}
    SQLiteRepository(Path(os.environ["DATABASE_PATH"]))
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "yn-v037", "YN", 2024, "普通高校招生录取日报·7月29日", "云南省招生考试院",
                "https://www.ynzs.cn/html/content/5362.html#v037", "https://www.ynzs.cn/v037.pdf",
                "d" * 64, 1024, 2, "2026-09-06T00:00:00+00:00", "official",
            ),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,admitted_count,min_score,min_score_text,min_rank,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("yn-v037-2", "yn-v037", "YN", 2024, "普通高校招生录取日报·7月29日", 2, "5308", "云南师范大学", "LG-YB", "理工类·一本·录取日报", 2417, 505, "505", None, "最高录取分：615；原始志愿最低分：520；第一次征集最低分：508；第二次征集最低分：505", "official"),
                ("yn-v037-3", "yn-v037", "YN", 2024, "普通高校招生录取日报·7月29日", 3, "5316", "云南民族大学", "WS-YB", "文史类·一本·录取日报", 968, 543, "543", None, "最高录取分：600；原始志愿最低分：556；第一次征集最低分：551；第二次征集最低分：543", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/admissions/history?province_code=YN&target_rank=1",
            headers=headers,
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["years"] == [2024]
        assert payload["total"] == 2
        assert {item["admitted_count"] for item in payload["results"]} == {968, 2417}
        assert {item["min_score"] for item in payload["results"]} == {505, 543}
        assert all(item["min_rank"] is None for item in payload["results"])
        assert "六份" in payload["notice"]
        assert "征集最低分" in payload["notice"]
        assert "未发布最低位次" in payload["notice"]


def test_v038_fujian_history_preserves_groups_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v038-fujian"}
    SQLiteRepository(Path(os.environ["DATABASE_PATH"]))
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.executemany(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    "fj-v038-history", "FJ", 2026, "普通类本科批·常规志愿·历史科目组", "福建省教育考试院历史科目组投档最低分",
                    "https://www.eeafj.cn/gkptgkgsgg/20260725/14749.html", "https://www.eeafj.cn/u/cms/default/202607/20260725125600_988.zip",
                    "e" * 64, 1024, 1, "2026-09-07T00:00:00+00:00", "official",
                ),
                (
                    "fj-v038-physics", "FJ", 2026, "普通类本科批·常规志愿·物理科目组", "福建省教育考试院物理科目组投档最低分",
                    "https://www.eeafj.cn/gkptgkgsgg/20260725/14750.html", "https://www.eeafj.cn/u/cms/default/202607/20260725125521_975.zip",
                    "f" * 64, 2048, 1, "2026-09-07T00:00:00+00:00", "official",
                ),
            ],
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_rank,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("fj-v038-2", "fj-v038-history", "FJ", 2026, "普通类本科批·常规志愿·历史科目组", 2, "1001", "北京大学", "999", "历史类·999 不限选考科目", 690, None, None, "official"),
                ("fj-v038-3", "fj-v038-physics", "FJ", 2026, "普通类本科批·常规志愿·物理科目组", 2, "2323", "北京协和医学院", "500", "物理类·500 选考化学", 601, None, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/admissions/history?province_code=FJ&target_rank=1",
            headers=headers,
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["years"] == [2026]
        assert payload["total"] == 2
        assert {item["major_code"] for item in payload["results"]} == {"500", "999"}
        assert {item["min_score"] for item in payload["results"]} == {601, 690}
        assert all(item["min_rank"] is None for item in payload["results"])
        assert "扫描PDF" in payload["notice"]
        assert "未发布最低位次" in payload["notice"]


def test_v034_gansu_history_preserves_policy_free_total_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v034-gansu"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("gs-v034", "GS", 2024, "本科批（C段）·物理类", "甘肃省教育考试院", "https://www.ganseea.cn/shouyegonggao/1181.html", "https://www.ganseea.cn/v034.xls", "9" * 64, 1024, 1, "2026-09-06T00:00:00+00:00", "official"),
        )
        db.execute(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("gs-v034-3", "gs-v034", "GS", 2024, "本科批（C段）·物理类", 3, "1002", "清华大学", "014", "物理类·普通类", 682, None, None, None, "不含政策性照顾加分总分662；语数之和240", "official"),
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=GS&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 1
        assert payload["years"] == [2024]
        assert payload["results"][0]["min_rank"] is None
        assert payload["results"][0]["tie_breaker"].startswith("不含政策性照顾加分总分662")
        assert "自2025年起" in payload["notice"]
        assert "只覆盖2024年" in payload["notice"]


def test_v028_hebei_history_preserves_major_tie_breaker_no_source_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v028-hebei"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("hb-v028", "HB", 2026, "本科批·物理科目组合", "河北省教育考试院", "https://www.hebeea.edu.cn/v028", "https://file.hebeea.edu.cn/v028.xlsx", "3" * 64, 1024, 2, "2026-09-04T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("hb-v028-6", "hb-v028", "HB", 2026, "本科批·物理科目组合", 6, "0118", "北京理工大学[公办]", "06", "工科试验班(未来精工技术)", 678, None, None, None, "语数231；语数最高121", "official"),
                ("hb-v028-7", "hb-v028", "HB", 2026, "本科批·物理科目组合", 7, "0556", "海南比勒费尔德应用科学大学[中外合作办学]", "06", "软件工程", None, "控制线上无合格生源", None, None, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=HB&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert all(item["min_rank"] is None for item in payload["results"])
        assert {item["min_score_text"] for item in payload["results"]} == {None, "控制线上无合格生源"}
        assert payload["results"][0]["major_name"] == "工科试验班(未来精工技术)"
        assert payload["results"][0]["tie_breaker"].startswith("语数231")
        assert "不直接发布最低位次" in payload["notice"]
        assert "控制线上无合格生源" in payload["notice"]


def test_v029_heilongjiang_history_preserves_group_ties_no_score_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v029-heilongjiang"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("hl-v029", "HL", 2026, "普通本科批·物理类", "黑龙江省招生考试院", "https://jyt.hlj.gov.cn/v029", "https://www.lzk.hl.cn/v029.xlsx", "4" * 64, 1024, 2, "2026-09-04T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("hl-v029-3", "hl-v029", "HL", 2026, "普通本科批·物理类", 3, "1001", "北京大学", "008", "北京大学物理类第008组(化学)", 692, None, None, None, "语数之和263；语数最高136", "official"),
                ("hl-v029-4", "hl-v029", "HL", 2026, "普通本科批·物理类", 4, "3224", "上海兴伟学院", "004", "上海兴伟学院物理类第004组(不限)", None, "未产生投档分", None, None, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=HL&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert all(item["min_rank"] is None for item in payload["results"])
        assert {item["min_score_text"] for item in payload["results"]} == {None, "未产生投档分"}
        assert payload["results"][0]["major_name"] == "北京大学物理类第008组(化学)"
        assert payload["results"][0]["tie_breaker"].startswith("语数之和263")
        assert "不直接发布最低位次" in payload["notice"]
        assert "未产生投档分" in payload["notice"]


def test_v030_hainan_history_preserves_group_subject_code_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v030-hainan"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("hi-v030", "HI", 2026, "本科普通批（含少数民族班）", "海南省考试局", "https://ea.hainan.gov.cn/v030", "https://ea.hainan.gov.cn/v030.xls", "5" * 64, 1024, 2, "2026-09-05T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("hi-v030-3", "hi-v030", "HI", 2026, "本科普通批（含少数民族班）", 3, "0001", "北京大学", "03", "北京大学(03)", 827, None, None, None, "科目要求代码：000", "official"),
                ("hi-v030-4", "hi-v030", "HI", 2026, "本科普通批（含少数民族班）", 4, "0001", "北京大学", "04", "北京大学(04)", 837, None, None, None, "科目要求代码：54", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=HI&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert all(item["min_rank"] is None for item in payload["results"])
        group_04 = next(item for item in payload["results"] if item["major_code"] == "04")
        assert group_04["major_name"] == "北京大学(04)"
        assert group_04["tie_breaker"] == "科目要求代码：54"
        assert "不直接发布最低位次" in payload["notice"]
        assert "科目要求原始代码" in payload["notice"]


def test_v031_shanxi_history_preserves_group_ties_empty_score_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v031-shanxi"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("sx-v031", "SX", 2026, "普通本科批", "山西省招生考试管理中心", "http://www.sxkszx.cn/v031", "http://www.sxkszx.cn/v031.pdf", "6" * 64, 1024, 2, "2026-09-05T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("sx-v031-1", "sx-v031", "SX", 2026, "普通本科批", 2, "1001", "北京大学", "301", "物理类·第301组", 686, None, None, None, "语数之和259；语数最高132；外语137", "official"),
                ("sx-v031-2", "sx-v031", "SX", 2026, "普通本科批", 3, "2379", "山东英才学院", "001", "历史类·第001组", None, "未投档", None, None, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=SX&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert {item["min_score_text"] for item in payload["results"]} == {None, "未投档"}
        scored = next(item for item in payload["results"] if item["min_score"] is not None)
        assert scored["major_name"] == "物理类·第301组"
        assert scored["tie_breaker"] == "语数之和259；语数最高132；外语137"
        assert "不直接发布最低位次" in payload["notice"]


def test_v031_guizhou_history_preserves_major_type_counts_rank_and_filters_rank():
    headers = {"Authorization": "Bearer demo:demo-v031-guizhou"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("gz-v031", "GZ", 2025, "普通类本科批", "贵州省招生考试院", "https://zsksy.guizhou.gov.cn/v031", "https://zsksy.guizhou.gov.cn/v031.pdf", "7" * 64, 1024, 2, "2026-09-05T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,admitted_count,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("gz-v031-1", "gz-v031", "GZ", 2025, "普通类本科批", 2, "0001", "阿坝师范学院", "101", "历史类·汉语言文学（一般统考生）", 1, 1, 542, None, 10019, None, "招考类型：一般统考生", "official"),
                ("gz-v031-2", "gz-v031", "GZ", 2025, "普通类本科批", 3, "0007", "安徽财经大学", "101", "历史类·金融学类（一般统考生）", 2, 2, 578, None, 4353, None, "招考类型：一般统考生", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=GZ&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 1
        result = payload["results"][0]
        assert result["major_name"] == "历史类·汉语言文学（一般统考生）"
        assert result["plan_count"] == 1
        assert result["admitted_count"] == 1
        assert result["min_rank"] == 10019
        assert result["tie_breaker"] == "招考类型：一般统考生"
        assert "最低位次" in payload["notice"]


def test_v032_chongqing_and_inner_mongolia_history_ignore_rank_and_explain_scope():
    headers = {"Authorization": "Bearer demo:demo-v032-cq-nm"}
    SQLiteRepository(Path(os.environ["DATABASE_PATH"]))
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.executemany(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("cq-v032", "CQ", 2026, "本科批·物理·平行志愿", "重庆市教育考试院", "http://www.cqksy.cn/v032", "http://www.cqksy.cn/v032.pdf", "8" * 64, 1024, 1, "2026-09-06T00:00:00+00:00", "official"),
                ("nm-v032", "NM", 2025, "本科批第一次投档", "内蒙古自治区教育考试院", "https://www.nm.zsks.cn/v032", "https://www.nm.zsks.cn/v032.json", "9" * 64, 1024, 1, "2026-09-06T00:00:00+00:00", "official"),
            ],
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,admitted_count,min_score,min_rank,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("cq-v032-1", "cq-v032", "CQ", 2026, "本科批·物理·平行志愿", 4, "1101", "北京大学", "548", "物理类·理科试验班类", None, 693, None, "语数之和273；语数最高144；外语140；首选科目89", "official"),
                ("nm-v032-1", "nm-v032", "NM", 2025, "本科批第一次投档", 2, "003", "中央民族大学", "001", "历史类·专业组001（普通类）", 55, 615, None, "最高分637；语数之和227；语数最高129；外语133.5", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        chongqing = client.get("/api/v1/admissions/history?province_code=CQ&target_rank=1", headers=headers).json()
        inner_mongolia = client.get("/api/v1/admissions/history?province_code=NM&target_rank=1", headers=headers).json()
        assert chongqing["total"] == 1
        assert chongqing["years"] == [2026]
        assert chongqing["results"][0]["min_rank"] is None
        assert chongqing["results"][0]["tie_breaker"].endswith("首选科目89")
        assert "不直接发布最低位次" in chongqing["notice"]
        assert inner_mongolia["total"] == 1
        assert inner_mongolia["years"] == [2025]
        assert inner_mongolia["results"][0]["admitted_count"] == 55
        assert inner_mongolia["results"][0]["min_rank"] is None
        assert "本科批第一次投档" in inner_mongolia["notice"]


def test_v032_shaanxi_filters_rank_while_xinjiang_ignores_rank():
    headers = {"Authorization": "Bearer demo:demo-v032-sn-xj"}
    SQLiteRepository(Path(os.environ["DATABASE_PATH"]))
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.executemany(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("sn-v032", "SN", 2024, "本科一批正式投档·文史", "陕西省教育考试院", "https://www.sneac.com/v032", "https://www.sneac.com/v032.html", "a" * 64, 1024, 2, "2026-09-06T00:00:00+00:00", "official"),
                ("xj-v032", "XJ", 2026, "普通类本科一批次·文史", "新疆教育考试院", "https://www.xjzk.gov.cn/v032", "https://www.xjzk.gov.cn/v032.pdf", "b" * 64, 1024, 1, "2026-09-06T00:00:00+00:00", "official"),
            ],
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,plan_count,admitted_count,min_score,min_rank,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("sn-v032-1", "sn-v032", "SN", 2024, "本科一批正式投档·文史", 2, "1001", "北京大学", "W01", "文史·本科一批院校投档", 21, 21, 643, 26, None, "official"),
                ("sn-v032-2", "sn-v032", "SN", 2024, "本科一批正式投档·文史", 3, "9999", "远位次大学", "W01", "文史·本科一批院校投档", 1, 1, 400, 99999, None, "official"),
                ("xj-v032-1", "xj-v032", "XJ", 2026, "普通类本科一批次·文史", 3, "1001", "北京大学", "W01", "文史·普通类本科一批次院校投档", 17, 17, 630, None, "最高投档分658；最低投档排序：总分630；语文132；综合235；数学117", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        shaanxi = client.get("/api/v1/admissions/history?province_code=SN&target_rank=100", headers=headers).json()
        xinjiang = client.get("/api/v1/admissions/history?province_code=XJ&target_rank=1", headers=headers).json()
        assert shaanxi["total"] == 1
        assert shaanxi["results"][0]["min_rank"] == 26
        assert "最低位次" in shaanxi["notice"]
        assert xinjiang["total"] == 1
        assert xinjiang["results"][0]["min_rank"] is None
        assert xinjiang["results"][0]["tie_breaker"].startswith("最高投档分658")
        assert "不直接发布最低位次" in xinjiang["notice"]


def test_v033_tianjin_and_ningxia_history_ignore_rank_and_preserve_official_scope():
    headers = {"Authorization": "Bearer demo:demo-v033-tj-nx"}
    SQLiteRepository(Path(os.environ["DATABASE_PATH"]))
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.executemany(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("tj-v033", "TJ", 2024, "普通类本科批次A阶段", "天津市教育招生考试院", "https://gaokao.chsi.com.cn/tj-v033", "https://example.com/tj-v033.pdf", "c" * 64, 1024, 2, "2026-09-06T00:00:00+00:00", "official"),
                ("nx-v033", "NX", 2025, "普通类本科批B段", "宁夏教育考试院", "https://www.eol.cn/nx-v033", "https://example.com/nx-v033.pdf", "d" * 64, 1024, 1, "2026-09-06T00:00:00+00:00", "official"),
            ],
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("tj-v033-1", "tj-v033", "TJ", 2024, "普通类本科批次A阶段", 54, "0056", "北京大学", "02", "综合改革·北京大学02专业组", None, "674分及以上", None, "语文119；数学134；外语141", "official"),
                ("tj-v033-2", "tj-v033", "TJ", 2024, "普通类本科批次A阶段", 3, "0002", "安徽财经大学", "01", "综合改革·安徽财经大学01专业组", 582, None, None, "语文107；数学110；外语92", "official"),
                ("nx-v033-1", "nx-v033", "NX", 2025, "普通类本科批B段", 2, "1001", "北京大学", "002", "历史类·002专业组(选考科目不限)", 637, None, None, "语数之和236；语数最高119；外语131；首选科目82；再选最高96；再选次高92", "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        tianjin = client.get("/api/v1/admissions/history?province_code=TJ&target_rank=1", headers=headers).json()
        ningxia = client.get("/api/v1/admissions/history?province_code=NX&target_rank=1", headers=headers).json()
        assert tianjin["total"] == 2
        assert tianjin["years"] == [2024]
        assert {item["min_score_text"] for item in tianjin["results"]} == {None, "674分及以上"}
        assert all(item["min_rank"] is None for item in tianjin["results"])
        assert "674分及以上" in tianjin["notice"]
        assert ningxia["total"] == 1
        assert ningxia["years"] == [2025]
        assert ningxia["results"][0]["major_name"].startswith("历史类")
        assert ningxia["results"][0]["tie_breaker"].endswith("再选次高92")
        assert "不直接发布最低位次" in ningxia["notice"]


def test_v027_hubei_history_preserves_tie_breaker_no_filing_and_ignores_rank_filter():
    headers = {"Authorization": "Bearer demo:demo-v027-hubei"}
    db = sqlite3.connect(os.environ["DATABASE_PATH"])
    try:
        db.execute(
            "INSERT INTO admission_source_documents(id,province_code,admission_year,batch,title,page_url,download_url,file_sha256,file_size,row_count,retrieved_at,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("hu-v027", "HU", 2026, "本科普通批·首选物理", "湖北省教育厅（省招办）", "https://jyt.hubei.gov.cn/v027", "https://jyt.hubei.gov.cn/v027.pdf", "2" * 64, 1024, 2, "2026-09-04T00:00:00+00:00", "official"),
        )
        db.executemany(
            "INSERT INTO admission_historical_results(id,source_document_id,province_code,admission_year,batch,source_row,university_code,university_name,major_code,major_name,min_score,min_score_text,min_rank,min_rank_text,tie_breaker,data_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                ("hu-v027-3", "hu-v027", "HU", 2026, "本科普通批·首选物理", 3, "A001", "北京大学", "07", "首选物理·北京大学第07组（再选化）", 693, None, None, None, "语数266；语数最高136", "official"),
                ("hu-v027-4", "hu-v027", "HU", 2026, "本科普通批·首选物理", 4, "C201", "武汉东湖学院", "09", "首选物理·武汉东湖学院第09组（再选不限）", None, "无出档考生", None, None, None, "official"),
            ],
        )
        db.commit()
    finally:
        db.close()

    with TestClient(app) as client:
        response = client.get("/api/v1/admissions/history?province_code=HU&target_rank=10000", headers=headers)
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 2
        assert all(item["min_rank"] is None for item in payload["results"])
        assert {item["min_score_text"] for item in payload["results"]} == {None, "无出档考生"}
        assert payload["results"][0]["tie_breaker"].startswith("语数266")
        assert "投档最低分为空" in payload["notice"]

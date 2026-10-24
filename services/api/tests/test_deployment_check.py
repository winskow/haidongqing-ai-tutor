import httpx
import pytest

from scripts.check_deployment import DeploymentChecker, validate_base_url


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Request-ID": "release-check-1",
}


def production_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/health":
        return httpx.Response(200, json={"status": "ok", "version": "0.44.0"}, headers=SECURITY_HEADERS)
    if request.url.path == "/ready":
        return httpx.Response(200, json={"status": "ready", "environment": "production", "checks": {"data_store": True}, "errors": []}, headers=SECURITY_HEADERS)
    if request.url.path == "/legal/privacy":
        return httpx.Response(200, text="<h1>隐私政策</h1>", headers={"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'none'"})
    if request.url.path == "/legal/account-deletion":
        return httpx.Response(200, text="<h1>账号与数据删除</h1>", headers={"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'none'"})
    if request.url.path == "/api/v1/profile":
        return httpx.Response(401, json={"detail": "Not authenticated"}, headers={**SECURITY_HEADERS, "Cache-Control": "no-store"})
    if request.url.path == "/api/v1/account":
        return httpx.Response(200, json={"user_id": "release-user", "entitlement": {"tier": "free"}})
    if request.url.path == "/api/v1/admissions/coverage":
        return httpx.Response(200, json={"total_provinces": 31, "provinces": [{}] * 31})
    if request.url.path == "/api/v1/tutor/status":
        return httpx.Response(200, json={"enabled": True, "available": True})
    if request.url.path == "/api/v1/operations/runtime":
        return httpx.Response(200, json={
            "app_version": "0.44.0", "environment": "production",
            "process_started_at": "2026-10-25T00:00:00Z", "generated_at": "2026-10-25T00:01:00Z",
            "uptime_seconds": 60.0, "active_requests": 1, "total_requests": 10,
            "responses_2xx": 8, "responses_3xx": 0, "responses_4xx": 1, "responses_5xx": 1,
            "average_duration_ms": 25.0, "max_duration_ms": 100.0,
        }, headers={**SECURITY_HEADERS, "Cache-Control": "no-store"})
    return httpx.Response(404, json={"detail": "Not Found"})


def test_deployment_checker_accepts_a_release_ready_api():
    checker = DeploymentChecker("https://api.example.com/", transport=httpx.MockTransport(production_handler))
    try:
        results = checker.run()
    finally:
        checker.close()
    assert len(results) == 7
    assert all(result.passed for result in results)


def test_deployment_checker_runs_authenticated_read_only_checks_without_exposing_token():
    token = "release-test-token"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/api/v1/account", "/api/v1/admissions/coverage", "/api/v1/tutor/status"}:
            assert request.headers.get("Authorization") == f"Bearer {token}"
        else:
            assert "Authorization" not in request.headers
        return production_handler(request)

    checker = DeploymentChecker(
        "https://api.example.com",
        bearer_token=token,
        require_authenticated=True,
        transport=httpx.MockTransport(handler),
    )
    try:
        results = checker.run()
    finally:
        checker.close()

    assert len(results) == 10
    assert all(result.passed for result in results)
    assert token not in repr(results)


def test_deployment_checker_can_require_an_authenticated_test_token():
    checker = DeploymentChecker(
        "https://api.example.com",
        require_authenticated=True,
        transport=httpx.MockTransport(production_handler),
    )
    try:
        results = checker.run()
    finally:
        checker.close()

    auth_result = next(result for result in results if result.name == "登录态 E2E")
    assert not auth_result.passed
    assert "RELEASE_BEARER_TOKEN" in auth_result.detail


def test_deployment_checker_runs_operations_check_without_leaking_or_misrouting_key():
    operations_key = "operations-release-key-1234567890abcdef"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/operations/runtime":
            assert request.headers.get("X-Operations-Key") == operations_key
        else:
            assert "X-Operations-Key" not in request.headers
        assert "Authorization" not in request.headers
        return production_handler(request)

    checker = DeploymentChecker(
        "https://api.example.com",
        operations_key=operations_key,
        require_operations=True,
        transport=httpx.MockTransport(handler),
    )
    try:
        results = checker.run()
    finally:
        checker.close()

    assert len(results) == 8
    assert all(result.passed for result in results)
    assert operations_key not in repr(results)


def test_deployment_checker_can_require_an_operations_key():
    checker = DeploymentChecker(
        "https://api.example.com",
        require_operations=True,
        transport=httpx.MockTransport(production_handler),
    )
    try:
        results = checker.run()
    finally:
        checker.close()

    operations_result = next(result for result in results if result.name == "运营指标 E2E")
    assert not operations_result.passed
    assert "RELEASE_OPERATIONS_KEY" in operations_result.detail


def test_deployment_checker_rejects_cacheable_operations_metrics():
    def handler(request: httpx.Request) -> httpx.Response:
        response = production_handler(request)
        if request.url.path == "/api/v1/operations/runtime":
            del response.headers["Cache-Control"]
        return response

    checker = DeploymentChecker(
        "https://api.example.com",
        operations_key="operations-release-key-1234567890abcdef",
        transport=httpx.MockTransport(handler),
    )
    try:
        results = checker.run()
    finally:
        checker.close()

    operations_result = next(result for result in results if result.name == "运营运行指标读取")
    assert not operations_result.passed
    assert "缓存策略" in operations_result.detail


def test_deployment_checker_rejects_placeholder_legal_pages_and_unready_config():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ready":
            return httpx.Response(503, json={"status": "not_ready", "environment": "production", "errors": ["隐私邮箱未配置"]})
        response = production_handler(request)
        if request.url.path == "/legal/privacy":
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    checker = DeploymentChecker("https://api.example.com", transport=httpx.MockTransport(handler))
    try:
        results = checker.run()
    finally:
        checker.close()
    failed_names = {result.name for result in results if not result.passed}
    assert "生产就绪 /ready" in failed_names
    assert "公开页面 /legal/privacy" in failed_names


def test_deployment_checker_rejects_missing_security_headers_and_unverified_data_store():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "version": "0.44.0"})
        if request.url.path == "/ready":
            return httpx.Response(200, json={"status": "ready", "environment": "production", "errors": []}, headers=SECURITY_HEADERS)
        return production_handler(request)

    checker = DeploymentChecker("https://api.example.com", transport=httpx.MockTransport(handler))
    try:
        results = checker.run()
    finally:
        checker.close()

    failed_names = {result.name for result in results if not result.passed}
    assert "生产安全响应头" in failed_names
    assert "生产就绪 /ready" in failed_names


@pytest.mark.parametrize("value", [
    "", "http://api.example.com", "api.example.com",
    "https://user:secret@api.example.com", "https://api.example.com/v1", "https://api.example.com?token=secret",
])
def test_validate_base_url_rejects_unsafe_release_targets(value: str):
    with pytest.raises(ValueError):
        validate_base_url(value)


def test_validate_base_url_allows_local_http_only_when_explicit():
    assert validate_base_url("http://127.0.0.1:8000/", allow_http=True) == "http://127.0.0.1:8000"


def test_deployment_checker_rejects_header_injection_in_test_token():
    with pytest.raises(ValueError, match="Token 格式无效"):
        DeploymentChecker("https://api.example.com", bearer_token="safe\r\nX-Leak: value")


def test_deployment_checker_rejects_header_injection_in_operations_key():
    with pytest.raises(ValueError, match="运营测试密钥格式无效"):
        DeploymentChecker("https://api.example.com", operations_key="safe\r\nX-Leak: value")

import httpx
import pytest

from scripts.check_deployment import DeploymentChecker, validate_base_url


def production_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/health":
        return httpx.Response(200, json={"status": "ok", "version": "0.44.0"})
    if request.url.path == "/ready":
        return httpx.Response(200, json={"status": "ready", "environment": "production", "errors": []})
    if request.url.path == "/legal/privacy":
        return httpx.Response(200, text="<h1>隐私政策</h1>", headers={"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'none'"})
    if request.url.path == "/legal/account-deletion":
        return httpx.Response(200, text="<h1>账号与数据删除</h1>", headers={"Content-Type": "text/html; charset=utf-8", "Content-Security-Policy": "default-src 'none'"})
    if request.url.path == "/api/v1/profile":
        return httpx.Response(401, json={"detail": "Not authenticated"})
    return httpx.Response(404, json={"detail": "Not Found"})


def test_deployment_checker_accepts_a_release_ready_api():
    checker = DeploymentChecker("https://api.example.com/", transport=httpx.MockTransport(production_handler))
    try:
        results = checker.run()
    finally:
        checker.close()
    assert len(results) == 6
    assert all(result.passed for result in results)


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


@pytest.mark.parametrize("value", [
    "", "http://api.example.com", "api.example.com",
    "https://user:secret@api.example.com", "https://api.example.com/v1", "https://api.example.com?token=secret",
])
def test_validate_base_url_rejects_unsafe_release_targets(value: str):
    with pytest.raises(ValueError):
        validate_base_url(value)


def test_validate_base_url_allows_local_http_only_when_explicit():
    assert validate_base_url("http://127.0.0.1:8000/", allow_http=True) == "http://127.0.0.1:8000"

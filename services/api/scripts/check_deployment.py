"""Read-only smoke checks for a deployed production API."""

import argparse
import os
import sys
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str


def validate_base_url(value: str, allow_http: bool = False) -> str:
    normalized = value.strip().rstrip("/")
    parsed = urlsplit(normalized)
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parsed.scheme not in allowed_schemes or not parsed.hostname:
        requirement = "HTTP(S)" if allow_http else "HTTPS"
        raise ValueError(f"部署地址必须是完整的 {requirement} URL")
    if parsed.username or parsed.password:
        raise ValueError("部署地址不能包含用户名或密码")
    if parsed.path not in {"", "/"}:
        raise ValueError("部署地址只能填写域名和端口，不能包含路径")
    if parsed.query or parsed.fragment:
        raise ValueError("部署地址不能包含查询参数或片段")
    return normalized


class DeploymentChecker:
    def __init__(
        self,
        base_url: str,
        *,
        allow_http: bool = False,
        bearer_token: str = "",
        require_authenticated: bool = False,
        operations_key: str = "",
        require_operations: bool = False,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = validate_base_url(base_url, allow_http)
        if "\r" in bearer_token or "\n" in bearer_token:
            raise ValueError("登录态测试 Token 格式无效")
        if "\r" in operations_key or "\n" in operations_key:
            raise ValueError("运营测试密钥格式无效")
        self.bearer_token = bearer_token.strip()
        self.require_authenticated = require_authenticated
        self.operations_key = operations_key.strip()
        self.require_operations = require_operations
        self.client = httpx.Client(base_url=self.base_url, timeout=10, follow_redirects=False, transport=transport)

    def close(self) -> None:
        self.client.close()

    def _get(self, path: str, *, authenticated: bool = False, operations: bool = False) -> httpx.Response | CheckResult:
        headers = {"User-Agent": "haidongqing-release-smoke/0.44"}
        if authenticated and self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        if operations and self.operations_key:
            headers["X-Operations-Key"] = self.operations_key
        try:
            return self.client.get(path, headers=headers)
        except httpx.HTTPError as exc:
            return CheckResult(path, False, f"网络请求失败：{exc}")

    def _authenticated_json_check(self, path: str, name: str, validator: Callable[[Any], bool]) -> CheckResult:
        response = self._get(path, authenticated=True)
        if isinstance(response, CheckResult):
            return CheckResult(name, False, response.detail)
        try:
            payload = response.json()
            passed = response.status_code == 200 and bool(validator(payload))
            detail = "登录态只读检查通过" if passed else f"HTTP {response.status_code}，响应结构或登录态不符合预期"
        except ValueError:
            passed, detail = False, f"HTTP {response.status_code}，响应不是 JSON"
        return CheckResult(name, passed, detail)

    def _operations_json_check(self, path: str, name: str, validator: Callable[[Any], bool]) -> CheckResult:
        response = self._get(path, operations=True)
        if isinstance(response, CheckResult):
            return CheckResult(name, False, response.detail)
        try:
            payload = response.json()
            passed = (
                response.status_code == 200
                and response.headers.get("cache-control") == "no-store"
                and bool(validator(payload))
            )
            detail = "运营密钥只读检查通过且响应禁止缓存" if passed else f"HTTP {response.status_code}，响应结构、缓存策略或运营密钥不符合预期"
        except ValueError:
            passed, detail = False, f"HTTP {response.status_code}，响应不是 JSON"
        return CheckResult(name, passed, detail)

    @staticmethod
    def _valid_runtime_metrics(payload: Any) -> bool:
        integer_fields = (
            "active_requests", "total_requests", "responses_2xx", "responses_3xx",
            "responses_4xx", "responses_5xx",
        )
        duration_fields = ("uptime_seconds", "average_duration_ms", "max_duration_ms")
        return bool(
            isinstance(payload, dict)
            and payload.get("environment") == "production"
            and payload.get("app_version")
            and payload.get("process_started_at")
            and payload.get("generated_at")
            and all(type(payload.get(field)) is int and payload[field] >= 0 for field in integer_fields)
            and all(
                type(payload.get(field)) in {int, float} and payload[field] >= 0
                for field in duration_fields
            )
            and payload["max_duration_ms"] >= payload["average_duration_ms"]
        )

    @staticmethod
    def _security_headers_check(response: httpx.Response) -> CheckResult:
        request_id = response.headers.get("x-request-id", "")
        required_headers = {
            "X-Content-Type-Options": response.headers.get("x-content-type-options") == "nosniff",
            "X-Frame-Options": response.headers.get("x-frame-options") == "DENY",
            "Referrer-Policy": response.headers.get("referrer-policy") == "no-referrer",
            "Strict-Transport-Security": response.headers.get("strict-transport-security", "").startswith("max-age="),
            "X-Request-ID": (
                0 < len(request_id) <= 64
                and all(character.isalnum() or character in "-_." for character in request_id)
            ),
        }
        invalid = [name for name, valid in required_headers.items() if not valid]
        if invalid:
            return CheckResult("生产安全响应头", False, "缺失或不安全：" + "、".join(invalid))
        return CheckResult("生产安全响应头", True, "HSTS、防嗅探、防嵌入、来源策略和请求追踪均已启用")

    def run(self) -> list[CheckResult]:
        results: list[CheckResult] = []
        health = self._get("/health")
        if isinstance(health, CheckResult):
            results.append(health)
        else:
            try:
                payload = health.json()
                passed = health.status_code == 200 and payload.get("status") == "ok" and bool(payload.get("version"))
                detail = f"HTTP {health.status_code}，版本 {payload.get('version', '未知')}"
            except ValueError:
                passed, detail = False, f"HTTP {health.status_code}，响应不是 JSON"
            results.append(CheckResult("存活检查 /health", passed, detail))
            results.append(self._security_headers_check(health))

        ready = self._get("/ready")
        if isinstance(ready, CheckResult):
            results.append(ready)
        else:
            try:
                payload = ready.json()
                checks = payload.get("checks") if isinstance(payload.get("checks"), dict) else {}
                passed = (
                    ready.status_code == 200
                    and payload.get("status") == "ready"
                    and payload.get("environment") == "production"
                    and checks.get("data_store") is True
                )
                errors = payload.get("errors") or []
                detail = "生产配置及数据存储就绪" if passed else f"HTTP {ready.status_code}；" + ("；".join(map(str, errors)) or "生产环境或数据存储未就绪")
            except ValueError:
                passed, detail = False, f"HTTP {ready.status_code}，响应不是 JSON"
            results.append(CheckResult("生产就绪 /ready", passed, detail))

        for path, title in (("/legal/privacy", "隐私政策"), ("/legal/account-deletion", "账号与数据删除")):
            response = self._get(path)
            if isinstance(response, CheckResult):
                results.append(response)
                continue
            content_type = response.headers.get("content-type", "")
            csp = response.headers.get("content-security-policy", "")
            passed = (
                response.status_code == 200
                and content_type.startswith("text/html")
                and title in response.text
                and csp.startswith("default-src 'none'")
                and "x-robots-tag" not in response.headers
            )
            detail = "可公开提审" if passed else f"HTTP {response.status_code}，请检查正文、安全头及真实运营配置"
            results.append(CheckResult(f"公开页面 {path}", passed, detail))

        protected = self._get("/api/v1/profile")
        if isinstance(protected, CheckResult):
            results.append(protected)
        else:
            protected_passed = protected.status_code == 401 and protected.headers.get("cache-control") == "no-store"
            protected_detail = f"未携带 Token 时返回 HTTP {protected.status_code}，敏感响应禁止缓存"
            if protected.headers.get("cache-control") != "no-store":
                protected_detail += "（Cache-Control 应为 no-store）"
            results.append(CheckResult("未授权访问保护", protected_passed, protected_detail))

        hidden_paths = []
        for path in ("/docs", "/redoc", "/openapi.json"):
            response = self._get(path)
            hidden_paths.append(f"{path}={response.status_code}" if isinstance(response, httpx.Response) else f"{path}=网络失败")
        results.append(CheckResult("生产 API 文档关闭", all(item.endswith("=404") for item in hidden_paths), "，".join(hidden_paths)))

        if self.bearer_token:
            results.extend([
                self._authenticated_json_check(
                    "/api/v1/account", "登录态账号读取",
                    lambda payload: isinstance(payload, dict) and bool(payload.get("user_id")) and isinstance(payload.get("entitlement"), dict),
                ),
                self._authenticated_json_check(
                    "/api/v1/admissions/coverage", "登录态全国数据覆盖读取",
                    lambda payload: isinstance(payload, dict) and payload.get("total_provinces") == 31 and isinstance(payload.get("provinces"), list),
                ),
                self._authenticated_json_check(
                    "/api/v1/tutor/status", "登录态 Tutor 状态读取",
                    lambda payload: isinstance(payload, dict) and isinstance(payload.get("enabled"), bool) and isinstance(payload.get("available"), bool),
                ),
            ])
        elif self.require_authenticated:
            results.append(CheckResult("登录态 E2E", False, "请通过 RELEASE_BEARER_TOKEN 环境变量提供测试账号 Token"))

        if self.operations_key:
            results.append(self._operations_json_check(
                "/api/v1/operations/runtime",
                "运营运行指标读取",
                self._valid_runtime_metrics,
            ))
        elif self.require_operations:
            results.append(CheckResult("运营指标 E2E", False, "请通过 RELEASE_OPERATIONS_KEY 环境变量提供运营密钥"))
        return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="检查已部署的海冬青升学 AI 生产 API（只读）")
    parser.add_argument("base_url", nargs="?", default=os.getenv("RELEASE_API_URL", ""), help="例如 https://api.example.com；也可设置 RELEASE_API_URL")
    parser.add_argument("--allow-http", action="store_true", help="仅用于本地测试，正式部署不应使用")
    parser.add_argument("--require-authenticated", action="store_true", help="要求使用 RELEASE_BEARER_TOKEN 执行登录态只读检查")
    parser.add_argument("--require-operations", action="store_true", help="要求使用 RELEASE_OPERATIONS_KEY 执行运营指标只读检查")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        checker = DeploymentChecker(
            args.base_url,
            allow_http=args.allow_http,
            bearer_token=os.getenv("RELEASE_BEARER_TOKEN", ""),
            require_authenticated=args.require_authenticated,
            operations_key=os.getenv("RELEASE_OPERATIONS_KEY", ""),
            require_operations=args.require_operations,
        )
    except ValueError as exc:
        print(f"部署检查未开始：{exc}")
        return 2
    try:
        results = checker.run()
    finally:
        checker.close()
    for result in results:
        print(f"{'通过' if result.passed else '失败'} | {result.name} | {result.detail}")
    failures = [result for result in results if not result.passed]
    print(f"\n部署检查：{len(results) - len(failures)}/{len(results)} 项通过。")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

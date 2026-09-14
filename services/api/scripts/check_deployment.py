"""Read-only smoke checks for a deployed production API."""

import argparse
import os
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx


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
    def __init__(self, base_url: str, *, allow_http: bool = False, transport: httpx.BaseTransport | None = None):
        self.base_url = validate_base_url(base_url, allow_http)
        self.client = httpx.Client(base_url=self.base_url, timeout=10, follow_redirects=False, transport=transport)

    def close(self) -> None:
        self.client.close()

    def _get(self, path: str) -> httpx.Response | CheckResult:
        try:
            return self.client.get(path, headers={"User-Agent": "haidongqing-release-smoke/0.44"})
        except httpx.HTTPError as exc:
            return CheckResult(path, False, f"网络请求失败：{exc}")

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

        ready = self._get("/ready")
        if isinstance(ready, CheckResult):
            results.append(ready)
        else:
            try:
                payload = ready.json()
                passed = ready.status_code == 200 and payload.get("status") == "ready" and payload.get("environment") == "production"
                errors = payload.get("errors") or []
                detail = "生产配置就绪" if passed else f"HTTP {ready.status_code}；" + ("；".join(map(str, errors)) or "环境不是 production")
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
            results.append(CheckResult("未授权访问保护", protected.status_code == 401, f"未携带 Token 时返回 HTTP {protected.status_code}"))

        hidden_paths = []
        for path in ("/docs", "/redoc", "/openapi.json"):
            response = self._get(path)
            hidden_paths.append(f"{path}={response.status_code}" if isinstance(response, httpx.Response) else f"{path}=网络失败")
        results.append(CheckResult("生产 API 文档关闭", all(item.endswith("=404") for item in hidden_paths), "，".join(hidden_paths)))
        return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="检查已部署的海冬青升学 AI 生产 API（只读）")
    parser.add_argument("base_url", nargs="?", default=os.getenv("RELEASE_API_URL", ""), help="例如 https://api.example.com；也可设置 RELEASE_API_URL")
    parser.add_argument("--allow-http", action="store_true", help="仅用于本地测试，正式部署不应使用")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        checker = DeploymentChecker(args.base_url, allow_http=args.allow_http)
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

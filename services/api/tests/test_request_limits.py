import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import app, settings
from app.request_limits import RequestBodyLimitMiddleware


def test_api_rejects_declared_oversized_body_with_security_headers():
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/demo",
            content=b"x" * (settings.max_request_body_bytes + 1),
            headers={"Content-Type": "application/json", "X-Request-ID": "oversize-test"},
        )

    assert response.status_code == 413
    assert response.json() == {
        "detail": "请求体超过服务器允许的大小",
        "max_body_bytes": settings.max_request_body_bytes,
    }
    assert response.headers["x-request-id"] == "oversize-test"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_limit_covers_streamed_body_without_content_length():
    limited_app = FastAPI()
    limited_app.add_middleware(RequestBodyLimitMiddleware, max_body_bytes=8)

    @limited_app.post("/echo")
    async def echo(request: Request):
        return {"size": len(await request.body())}

    with TestClient(limited_app) as client:
        response = client.post("/echo", content=(chunk for chunk in (b"12345", b"6789")))

    assert response.status_code == 413
    assert response.json() == {"detail": "请求体超过服务器允许的大小", "max_body_bytes": 8}


def test_limit_replays_allowed_streamed_body_unchanged():
    limited_app = FastAPI()
    limited_app.add_middleware(RequestBodyLimitMiddleware, max_body_bytes=8)

    @limited_app.post("/echo")
    async def echo(request: Request):
        body = await request.body()
        return {"body": body.decode("ascii"), "size": len(body)}

    with TestClient(limited_app) as client:
        response = client.post("/echo", content=(chunk for chunk in (b"1234", b"5678")))

    assert response.status_code == 200
    assert response.json() == {"body": "12345678", "size": 8}


@pytest.mark.parametrize("value", [65_535, 10_485_761])
def test_request_body_limit_configuration_has_safe_bounds(value: int):
    with pytest.raises(ValidationError):
        Settings(max_request_body_bytes=value)

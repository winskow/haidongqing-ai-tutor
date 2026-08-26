import base64
import binascii
import hashlib
import hmac
import json
import time
from dataclasses import dataclass

import httpx
from fastapi import Depends, Header, HTTPException, status

from .config import Settings, get_settings


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str = ""
    provider: str = ""
    subject: str = ""


@dataclass(frozen=True)
class AuthenticatedIdentity:
    provider: str
    subject: str
    email: str = ""


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def issue_session_token(subject: str, provider: str, settings: Settings) -> str:
    payload = {
        "sub": subject,
        "provider": provider,
        "exp": int(time.time()) + settings.session_ttl_seconds,
    }
    encoded = _encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _encode(hmac.new(settings.session_signing_key.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest())
    return f"hdq.{encoded}.{signature}"


def verify_session_token(token: str, settings: Settings) -> AuthenticatedIdentity:
    try:
        prefix, encoded, signature = token.split(".", 2)
        expected = _encode(hmac.new(settings.session_signing_key.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest())
        if prefix != "hdq" or not hmac.compare_digest(signature, expected):
            raise ValueError
        payload = json.loads(_decode(encoded))
        if int(payload["exp"]) <= int(time.time()):
            raise ValueError
        subject = str(payload["sub"])
        provider = str(payload["provider"])
        if not subject or len(subject) > 256 or provider not in {"wechat_miniprogram"}:
            raise ValueError
        return AuthenticatedIdentity(provider=provider, subject=subject)
    except (ValueError, KeyError, TypeError, UnicodeDecodeError, binascii.Error, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已失效，请重新登录") from exc


async def get_authenticated_identity(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedIdentity:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少登录凭据")
    token = authorization.removeprefix("Bearer ").strip()
    if token.startswith("hdq."):
        return verify_session_token(token, settings)
    if settings.allow_demo_auth and settings.app_env == "development" and token.startswith("demo:"):
        user_id = token.removeprefix("demo:")
        if not user_id.startswith("demo-") or len(user_id) > 80:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的演示凭据")
        return AuthenticatedIdentity(provider="demo", subject=user_id)
    if not settings.supabase_configured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase 尚未配置")
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
                headers={"apikey": settings.supabase_service_role_key, "Authorization": f"Bearer {token}"},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="身份服务暂时不可用") from exc
    if response.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已失效，请重新登录")
    payload = response.json()
    return AuthenticatedIdentity(provider="supabase", subject=payload["id"], email=payload.get("email", ""))

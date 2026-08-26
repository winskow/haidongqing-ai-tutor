from dataclasses import dataclass

import httpx
from fastapi import Depends, Header, HTTPException, status

from .config import Settings, get_settings


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str = ""


async def get_current_user(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少登录凭据")
    token = authorization.removeprefix("Bearer ").strip()
    if settings.allow_demo_auth and settings.app_env == "development" and token.startswith("demo:"):
        user_id = token.removeprefix("demo:")
        if not user_id.startswith("demo-") or len(user_id) > 80:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的演示凭据")
        return CurrentUser(id=user_id)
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
    return CurrentUser(id=payload["id"], email=payload.get("email", ""))

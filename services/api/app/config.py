from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    ai_provider: str = "mock"
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
    allow_demo_auth: bool = True
    database_path: str = "data/haidongqing.db"
    allowed_origins: str = "http://localhost:8081,http://127.0.0.1:8081,http://localhost:19006"
    session_signing_key: str = "development-only-change-me"
    session_ttl_seconds: int = 2592000
    wechat_miniprogram_app_id: str = ""
    wechat_miniprogram_app_secret: str = ""
    free_ai_daily_message_limit: int = 20
    enable_demo_admission_recommendations: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def supabase_configured(self) -> bool:
        return bool(
            self.supabase_url.startswith("https://")
            and self.supabase_service_role_key
            and "your-project" not in self.supabase_url
        )

    @property
    def database_file(self) -> Path:
        path = Path(self.database_path)
        return path if path.is_absolute() else Path(__file__).parent.parent / path

    @property
    def wechat_miniprogram_configured(self) -> bool:
        return bool(self.wechat_miniprogram_app_id and self.wechat_miniprogram_app_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()

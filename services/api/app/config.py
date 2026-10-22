from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    ai_provider: str = "mock"
    ai_enabled: bool = True
    ai_provider_display_name: str = "OpenAI"
    ai_service_filing_number: str = ""
    operations_api_key: str = ""
    openai_api_key: str = ""
    openai_model: str = "gpt-5.6-luna"
    openai_moderation_model: str = "omni-moderation-latest"
    allow_demo_auth: bool = True
    database_path: str = "data/haidongqing.db"
    allowed_origins: str = "http://localhost:8081,http://127.0.0.1:8081,http://localhost:19006"
    session_signing_key: str = "development-only-change-me"
    session_ttl_seconds: int = 2592000
    max_request_body_bytes: int = Field(default=1_048_576, ge=65_536, le=10_485_760)
    wechat_miniprogram_app_id: str = ""
    wechat_miniprogram_app_secret: str = ""
    free_ai_daily_message_limit: int = 20
    legal_operator_name: str = "待配置运营主体"
    legal_contact_email: str = ""
    legal_policy_version: str = "2026-09-10"
    legal_policy_effective_date: date = date(2026, 9, 10)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def supabase_configured(self) -> bool:
        return bool(
            self.supabase_url.startswith("https://")
            and self.supabase_service_role_key
            and "your-project" not in self.supabase_url
            and "your-service-role" not in self.supabase_service_role_key
        )

    @property
    def openai_configured(self) -> bool:
        return bool(
            self.ai_provider.lower() == "openai"
            and len(self.openai_api_key.strip()) >= 20
            and "your-" not in self.openai_api_key.lower()
            and bool(self.openai_model.strip())
            and bool(self.openai_moderation_model.strip())
        )

    @property
    def allowed_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def database_file(self) -> Path:
        path = Path(self.database_path)
        return path if path.is_absolute() else Path(__file__).parent.parent / path

    @property
    def wechat_miniprogram_configured(self) -> bool:
        return bool(self.wechat_miniprogram_app_id and self.wechat_miniprogram_app_secret)

    @property
    def legal_documents_configured(self) -> bool:
        return bool(
            self.legal_operator_name.strip()
            and self.legal_operator_name != "待配置运营主体"
            and "@" in self.legal_contact_email
        )

    def production_configuration_errors(self) -> list[str]:
        """Return safe, secret-free reasons this configuration must not be released."""
        errors: list[str] = []
        if not self.supabase_configured:
            errors.append("Supabase URL 或 Service Role Key 未配置")
        if self.ai_enabled and not self.openai_configured:
            errors.append("AI_PROVIDER=openai、OPENAI_API_KEY 或模型配置未完成")
        if self.ai_enabled and not self.ai_provider_display_name.strip():
            errors.append("AI_PROVIDER_DISPLAY_NAME 未配置")
        if len(self.operations_api_key) < 32 or self.operations_api_key in {"replace-with-at-least-32-random-characters", "development-only-change-me"}:
            errors.append("OPERATIONS_API_KEY 必须使用至少32位随机密钥")
        if self.allow_demo_auth:
            errors.append("ALLOW_DEMO_AUTH 必须关闭")
        if len(self.session_signing_key) < 32 or self.session_signing_key in {"development-only-change-me", "replace-with-at-least-32-random-characters"}:
            errors.append("SESSION_SIGNING_KEY 必须使用至少32位随机密钥")
        if not self.wechat_miniprogram_configured:
            errors.append("微信小程序 AppID 或 AppSecret 未配置")
        if not self.legal_documents_configured:
            errors.append("真实运营主体或隐私联系邮箱未配置")
        invalid_origins = [
            origin for origin in self.allowed_origin_list
            if origin == "*" or not origin.startswith("https://") or "localhost" in origin or "127.0.0.1" in origin
        ]
        if not self.allowed_origin_list or invalid_origins:
            errors.append("ALLOWED_ORIGINS 在生产环境只能包含明确的 HTTPS 域名")
        return errors


@lru_cache
def get_settings() -> Settings:
    return Settings()

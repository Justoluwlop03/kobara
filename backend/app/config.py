from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./kobara_dev.db"
    secret_key: str = "dev-insecure-secret-change-me"
    environment: str = "development"
    demo_mode: bool = False
    cors_origins: str = "http://localhost:3000"
    # Shared with the website (frontend PROXY_SECRET) so the backend can trust the visitor IP it passes on.
    proxy_secret: str = ""
    # On Render (behind Cloudflare) the visitor's address arrives in True-Client-IP. Off for local development.
    trust_true_client_ip: bool = False
    demo_staff_password: str = "KobaraDemo#2026"

    staff_session_hours: int = 8

    # Any OpenAI-compatible chat API with tool calling. Groq by default.
    ai_provider: str = "groq"
    ai_api_key: str = ""
    ai_model: str = ""
    ai_base_url: str = ""  # blank = provider default
    ai_timeout_seconds: float = 30.0

    chat_session_days: int = 30

    # Private file storage (never served directly). Relative paths are inside backend/.
    upload_dir: str = "uploads"
    max_document_mb: int = 20

    email_mode: str = "preview"
    email_from: str = "no-reply@kobara.demo"

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and s.secret_key.startswith("dev-insecure"):
        raise RuntimeError("SECRET_KEY must be set in production")
    return s

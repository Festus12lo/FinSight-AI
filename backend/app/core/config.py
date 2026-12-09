from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env."""

    app_name: str = "FinSight AI API"
    api_v1_prefix: str = "/api/v1"
    environment: str = "development"  # development | production
    database_url: str = "sqlite:///./finsight.db"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Authentication (JWT) & Sample Setup
    jwt_secret: str = "finsight-local-dev-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7
    enable_demo_mode: bool = True
    auth_rate_limit_per_minute: int = 60

    # AI settings: auto | demo | gemini | openai
    ai_provider: str = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def validate_production_security(self) -> None:
        if self.environment.lower() == "production" and (
            self.jwt_secret == "finsight-local-dev-secret-change-in-production"
            or len(self.jwt_secret) < 24
        ):
            raise RuntimeError(
                "Production startup blocked: set a strong JWT_SECRET (24+ chars) in environment."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()

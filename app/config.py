from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    groq_api_key: str
    groq_model: str = "llama-3.3-70b-versatile"
    max_resume_bytes: int = 10 * 1024 * 1024

    # Privacy — resume text discarded after Groq call unless opted in
    store_resume_text: bool = False

    # JWT auth
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours
    session_secret_key: str | None = None

    frontend_url: str = "http://127.0.0.1:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"
    google_client_id: str | None = None
    google_client_secret: str | None = None
    session_cookie_secure: bool = False

    # Rate limiting & Quotas
    max_analyses_per_hour: int = 10
    min_seconds_between_analyses: int = 5

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Ensure PostgreSQL URLs from cloud providers use the asyncpg driver."""
        if value.startswith("postgres://"):
            return "postgresql+asyncpg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+asyncpg://" + value[len("postgresql://"):]
        return value

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: str) -> str:
        if len(value.strip()) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long.")
        return value

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_session_secret_key(self) -> str:
        return self.session_secret_key or self.jwt_secret_key


settings = Settings()

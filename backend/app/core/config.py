from functools import lru_cache
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment settings for AI Detective backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "AI Detective API"
    app_version: str = "1.0.0"
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=False, alias="DEBUG")
    api_prefix: str = "/api"
    host: str = Field(default="0.0.0.0", alias="BACKEND_HOST")
    port: int = Field(default=8000, alias="BACKEND_PORT")

    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/ai_detective",
        alias="DATABASE_URL",
    )
    db_pool_size: int = Field(default=5, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=10, alias="DB_MAX_OVERFLOW")
    enable_pgvector: bool = Field(default=True, alias="ENABLE_PGVECTOR")
    embedding_dimensions: int = Field(default=768, alias="EMBEDDING_DIMENSIONS")

    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    embedding_model: str = Field(default="text-embedding-004", alias="EMBEDDING_MODEL")
    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    openai_embedding_model: str = Field(default="text-embedding-3-small", alias="OPENAI_EMBEDDING_MODEL")
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")
    llm_retry_backoff_seconds: float = Field(default=0.25, alias="LLM_RETRY_BACKOFF_SECONDS")
    chunk_max_chars: int = Field(default=1800, alias="CHUNK_MAX_CHARS")
    chunk_overlap_chars: int = Field(default=250, alias="CHUNK_OVERLAP_CHARS")

    cors_origins_raw: str = Field(
        default="http://localhost:3000,http://localhost:5173",
        alias="CORS_ORIGINS",
    )

    upload_dir: str = Field(default="../case_data/uploads", alias="UPLOAD_DIR")
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, alias="MAX_UPLOAD_BYTES")
    allowed_upload_extensions_raw: str = Field(
        default=".pdf,.docx,.txt,.csv,.json,.eml,.md,.log",
        alias="ALLOWED_UPLOAD_EXTENSIONS",
    )

    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production-32bytes",
        alias="JWT_SECRET_KEY",
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=60 * 12, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    require_auth: bool = Field(default=False, alias="REQUIRE_AUTH")
    enable_local_ai_fallback: bool = Field(default=True, alias="ENABLE_LOCAL_AI_FALLBACK")

    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")
    auth_rate_limit_per_minute: int = Field(default=60, ge=1, alias="AUTH_RATE_LIMIT_PER_MINUTE")
    ai_rate_limit_per_minute: int = Field(default=60, ge=1, alias="AI_RATE_LIMIT_PER_MINUTE")
    upload_rate_limit_per_minute: int = Field(default=80, ge=1, alias="UPLOAD_RATE_LIMIT_PER_MINUTE")

    @field_validator("cors_origins_raw")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned == "*":
            raise ValueError("Wildcard '*' CORS origin is disallowed; provide explicit origins.")
        return cleaned

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]

    @property
    def allowed_upload_extensions(self) -> set[str]:
        return {
            ext.strip().lower() if ext.strip().startswith(".") else f".{ext.strip().lower()}"
            for ext in self.allowed_upload_extensions_raw.split(",")
            if ext.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()

"""Typed application settings loaded from environment / .env.

Single source of truth for configuration. Provider keys and the DB URL are
supplied later via .env; sensible mock-first defaults keep the app bootable
without them (ACTIVE_ENV defaults to TEST so nothing hits a paid provider).
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- App ----
    app_name: str = "DentalScribe API"
    environment: str = "local"
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000
    api_v1_prefix: str = "/api/v1"
    app_base_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:5173"

    # ---- TEST/ACTIVE dual-flow switch (see agents/backend.md) ----
    active_env: Literal["TEST", "ACTIVE"] = "TEST"
    # Optional per-provider overrides (fall back to active_env when unset), so a single
    # provider can go live independently - e.g. TRANSCRIPTION_ENV=ACTIVE with a Deepgram
    # key while OpenAI/S3 stay in TEST.
    transcription_env: Literal["TEST", "ACTIVE"] | None = None
    llm_env: Literal["TEST", "ACTIVE"] | None = None
    storage_env: Literal["TEST", "ACTIVE"] | None = None

    # ---- Database (async SQLAlchemy). Provided later via .env ----
    # e.g. postgresql+asyncpg://user:pass@host:5432/dbname
    database_url: str | None = None
    db_echo: bool = False

    # ---- JWT ----
    secret_key: str = "dev-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_minutes: int = 60 * 24 * 7

    # ---- Refresh-token cookie (httpOnly) ----
    # In production set cookie_secure=true. If the API and frontend are on different
    # sites (not sibling subdomains), set cookie_samesite="none" (requires secure=true).
    refresh_cookie_name: str = "ds_refresh"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_domain: str | None = None

    # ---- CORS (comma-separated) ----
    allow_origins: str = "http://localhost:5173"

    # ---- OpenAI ----
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    # ---- Deepgram ----
    deepgram_api_key: str | None = None
    deepgram_model: str = "nova-3"
    deepgram_callback_secret: str | None = None

    # ---- Storage ----
    local_storage_dir: str = "storage"
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_region: str = "us-east-1"
    aws_s3_bucket: str | None = None

    # ---- Email / notifications (optional; off by default) ----
    enable_emails: bool = False
    sendgrid_api_key: str | None = None
    from_email: str | None = None

    # ---- Report sharing ----
    share_token_expiry_days: int = 30

    # ---- Knowledge base retrieval thresholds ----
    kb_similarity_high: float = 0.78
    kb_similarity_low: float = 0.62
    kb_min_chunks: int = 3
    kb_context_chunks: int = 8  # top-k KB chunks passed to the LLM as context

    # ---- Report generation ----
    # Below this transcript word count, the visit is treated as too brief for a
    # full care report (summary only) - avoids fabricating content from a keyword.
    report_min_transcript_words: int = 30

    @property
    def allow_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allow_origins.split(",") if o.strip()]

    def flow_for(self, provider: str) -> str:
        """Resolve TEST/ACTIVE for a provider, honoring its override then active_env."""
        override = getattr(self, f"{provider}_env", None)
        return override or self.active_env


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

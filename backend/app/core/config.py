"""Application configuration.

All secrets are read from the environment only and are never persisted to the
database (ADR-007). Local development defaults to SQLite so the full stack —
including benchmarks — runs without provisioning PostgreSQL.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AgentSkill Studio"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    debug: bool = False

    # Database: PostgreSQL in production (Docker Compose), SQLite for local dev.
    database_url: str = "sqlite:///./agentskill_studio.db"

    # Background jobs (optional at runtime — see ADR-006).
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    use_celery: bool = False

    # Provider API keys — environment only, never stored.
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # Execution limits / quotas.
    max_execution_seconds: int = 120
    max_output_chars: int = 200_000
    max_request_body_bytes: int = 1_000_000
    rate_limit_per_minute: int = 120

    # Sandbox.
    sandbox_backend: str = "auto"  # auto | docker | local
    sandbox_timeout_seconds: int = 60
    sandbox_memory_mb: int = 512
    sandbox_cpus: float = 1.0
    sandbox_max_output_bytes: int = 100_000

    # Skills directory (filesystem registry source).
    skills_dir: str = "../skills"

    # CORS (frontend dev server + preview hosts).
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()

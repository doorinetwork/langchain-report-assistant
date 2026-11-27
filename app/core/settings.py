
"""
app/core/settings.py

Application settings loaded from environment variables and project .env.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def load_env_file() -> None:
    """Load the project .env file into environment variables."""
    if not ENV_FILE.is_file():
        return

    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if not key:
            continue

        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]

        # Existing process environment variables take precedence.
        os.environ.setdefault(key, value)


class Settings(BaseModel):
    """Application configuration."""

    model_config = ConfigDict(extra="ignore")

    # Application
    APP_NAME: str = "LangChain Report Assistant"
    APP_ENV: str = "development"
    DEBUG: bool = True
    HOST: str = "127.0.0.1"
    PORT: int = Field(default=8001, ge=1, le=65535)
    LOG_LEVEL: str = "INFO"

    # Database
    DATABASE_URL: SecretStr = SecretStr("")
    DB_TIMEOUT_MS: int = Field(default=10000, gt=0)
    DB_READ_ONLY: bool = True

    # API
    OPENAI_API_KEY: SecretStr = SecretStr("")

    # Models
    LLM_MODEL: str
    EMBEDDING_MODEL: str
    RERANKER_MODEL: str

    # LLM
    LLM_TIMEOUT_SECONDS: int = Field(default=30, gt=0)

    # Embedding
    EMBEDDING_DEVICE: str = "cuda"
    EMBEDDING_NORMALIZE: bool = True
    EMBEDDING_QUERY_PREFIX: str = "query: "
    EMBEDDING_PASSAGE_PREFIX: str = "passage: "

    # Reranker
    RERANKER_DEVICE: str = "cuda"
    RERANK_BATCH_SIZE: int = Field(default=2, gt=0)
    RERANK_MAX_LENGTH: int = Field(default=512, gt=0)

    # RAG
    RETRIEVE_K: int = Field(default=8, gt=0)
    CONTEXT_K: int = Field(default=3, gt=0)
    CONTEXT_CHARS: int = Field(default=9000, gt=0)

    # Agent
    MAX_TOOL_CALLS: int = Field(default=4, gt=0)
    MAX_MODEL_CALLS: int = Field(default=14, gt=0)

    # Tracing
    LANGSMITH_TRACING: bool = False
    LANGCHAIN_TRACING_V2: bool = False

    # Test
    DAY30_REPORT_ID: int = Field(default=63, gt=0)
    DAY30_MISSING_ID: int = Field(default=999999, gt=0)

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        value = value.upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

        if value not in allowed:
            raise ValueError(f"Unsupported LOG_LEVEL: {value}")

        return value

    @property
    def database_url(self) -> str:
        """Return the database URL as a plain string for SQLAlchemy."""
        return self.DATABASE_URL.get_secret_value()

    @property
    def db_timeout_ms(self) -> int:
        """Return the database statement timeout in milliseconds."""
        return self.DB_TIMEOUT_MS


@lru_cache(maxsize=1)
def load_settings() -> Settings:
    """Create and cache the application settings."""
    load_env_file()

    values: dict[str, Any] = {
        field_name: os.environ[field_name]
        for field_name in Settings.model_fields
        if field_name in os.environ
    }

    return Settings(**values)


def validate_settings(config: Settings | None = None) -> bool:
    """Validate required settings and application constraints."""
    config = config or load_settings()

    database_url = config.database_url

    if database_url:
        if not database_url.startswith("postgresql+psycopg://"):
            raise ValueError(
                "DATABASE_URL must use postgresql+psycopg://"
            )

        if "CHANGE_ME" in database_url:
            raise ValueError(
                "DATABASE_URL contains a placeholder password."
            )

    if config.CONTEXT_K > config.RETRIEVE_K:
        raise ValueError("CONTEXT_K must not exceed RETRIEVE_K")

    if not config.DB_READ_ONLY:
        raise ValueError("DB_READ_ONLY must be True")

    if config.LANGSMITH_TRACING or config.LANGCHAIN_TRACING_V2:
        raise ValueError("Tracing must be disabled")

    return True


def get_settings_summary(
    config: Settings | None = None,
) -> dict[str, Any]:
    """Return a settings summary without exposing secrets."""
    config = config or load_settings()

    return {
        "app": {
            "name": config.APP_NAME,
            "env": config.APP_ENV,
            "debug": config.DEBUG,
            "host": config.HOST,
            "port": config.PORT,
        },
        "database": {
            "configured": bool(config.database_url),
            "read_only": config.DB_READ_ONLY,
            "timeout_ms": config.DB_TIMEOUT_MS,
        },
        "api": {
            "openai_api_key_configured": bool(
                config.OPENAI_API_KEY.get_secret_value()
            ),
        },
        "models": {
            "llm": config.LLM_MODEL,
            "embedding": config.EMBEDDING_MODEL,
            "reranker": config.RERANKER_MODEL,
        },
        "rag": {
            "retrieve_k": config.RETRIEVE_K,
            "context_k": config.CONTEXT_K,
            "context_chars": config.CONTEXT_CHARS,
        },
        "agent": {
            "max_tool_calls": config.MAX_TOOL_CALLS,
            "max_model_calls": config.MAX_MODEL_CALLS,
        },
        "tracing": {
            "langsmith": config.LANGSMITH_TRACING,
            "langchain": config.LANGCHAIN_TRACING_V2,
        },
    }

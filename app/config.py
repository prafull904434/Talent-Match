
"""Application settings, loaded from environment variables or a .env file."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_JWT_SECRET = "dev-only-secret-change-me-in-production-0000"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TalentMatch RAG"

    # Database
    database_url: str = "sqlite:///./talentmatch.db"

    # Authentication
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_expire_minutes: int = 60 * 24

    # LLM providers
    llm_provider: str = "auto"
    llm_model: str = "claude-opus-5-5"

    anthropic_api_key: str | None = None

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.1-flash"

    openai_api_key: str | None = None
    openai_model: str | None = None
    openai_base_url: str | None = None

    llm_effort_extraction: str = "low"
    llm_effort_scoring: str = "medium"
    llm_effort_chat: str = "medium"

    llm_fallbacks: bool = True

    # Embeddings
    embedding_provider: str = "auto"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    model_cache_dir: str = ".model_cache"

    # Retrieval and matching
    retrieval_top_n: int = 50
    llm_rerank_top_k: int = 10
    anonymize_for_scoring: bool = True

    # Uploads
    max_upload_mb: int = 10

    @property
    def resolved_llm_provider(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider

        if self.gemini_api_key or os.getenv("GOOGLE_API_KEY"):
            return "gemini"

        if self.anthropic_api_key or os.getenv("ANTHROPIC_API_KEY"):
            return "anthropic"

        if self.openai_api_key or os.getenv("OPENAI_API_KEY"):
            return "openai"

        return "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    APP_NAME: str = "DocuMind AI"
    APP_VERSION: str = "1.0.0"

    # LLM Provider
    LLM_PROVIDER: str = "gemini"  # gemini | openai_compatible | none
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Database
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'data' / 'documind.db').as_posix()}"

    # Storage
    DATA_DIR: str = str(BASE_DIR / "data")
    UPLOAD_DIR: str = str(BASE_DIR / "data" / "uploads")
    INDEX_DIR: str = str(BASE_DIR / "data" / "indexes")

    # Limits
    MAX_UPLOAD_SIZE_MB: int = 50
    MAX_PAGES_PER_DOCUMENT: int = 500
    ALLOWED_EXTENSIONS: List[str] = [".pdf", ".docx", ".pptx", ".xlsx", ".txt"]

    # Embeddings & Retrieval
    EMBEDDING_PROVIDER: str = "local"  # local | gemini
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    GEMINI_EMBEDDING_DIM: int = 768
    USE_SENTENCE_TRANSFORMERS: bool = True
    USE_CROSS_ENCODER: bool = False
    CROSS_ENCODER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    DEFAULT_CHUNK_SIZE: int = 800
    DEFAULT_CHUNK_OVERLAP: int = 120
    DEFAULT_TOP_K: int = 6

    # OCR
    TESSERACT_CMD: str = ""

    # Rate limit
    LLM_RATE_LIMIT_PER_MINUTE: int = 30
    UPLOAD_RATE_LIMIT_PER_MINUTE: int = 10

    # Anonymous session / public portfolio controls
    PUBLIC_SESSION_MODE: bool = False
    SESSION_TIMEOUT_MINUTES: int = 30
    SESSION_CLEANUP_INTERVAL_SECONDS: int = 300
    MAX_DOCS_PER_SESSION: int = 10
    MAX_SESSION_STORAGE_MB: int = 50
    MAX_AI_CALLS_PER_SESSION: int = 25

    # Optional persistent object storage (Supabase Storage REST API — free tier, no card required)
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "documind-uploads"

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def index_path(self) -> Path:
        p = Path(self.INDEX_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def data_path(self) -> Path:
        p = Path(self.DATA_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def active_llm_key_configured(self) -> bool:
        provider = self.LLM_PROVIDER.lower().strip()
        if provider == "gemini":
            return bool(self.GEMINI_API_KEY and self.GEMINI_API_KEY.strip())
        if provider == "openai_compatible":
            return bool(self.OPENAI_API_KEY and self.OPENAI_API_KEY.strip())
        return False

    @property
    def active_model(self) -> str:
        provider = self.LLM_PROVIDER.lower().strip()
        if provider == "gemini":
            return self.GEMINI_MODEL
        if provider == "openai_compatible":
            return self.OPENAI_MODEL
        return "none"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    # Ensure directories exist
    Path(s.DATA_DIR).mkdir(parents=True, exist_ok=True)
    Path(s.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    Path(s.INDEX_DIR).mkdir(parents=True, exist_ok=True)
    # Apply runtime overrides if saved
    return s


# Mutable runtime overrides for Settings UI (in-memory, never leaks keys in GET)
_runtime_overrides: dict = {}


def get_effective_config() -> dict:
    s = get_settings()
    return {
        "llm_provider": _runtime_overrides.get("llm_provider", s.LLM_PROVIDER),
        "gemini_model": _runtime_overrides.get("gemini_model", s.GEMINI_MODEL),
        "openai_model": _runtime_overrides.get("openai_model", s.OPENAI_MODEL),
        "openai_base_url": _runtime_overrides.get("openai_base_url", s.OPENAI_BASE_URL),
        "chunk_size": int(_runtime_overrides.get("chunk_size", s.DEFAULT_CHUNK_SIZE)),
        "chunk_overlap": int(_runtime_overrides.get("chunk_overlap", s.DEFAULT_CHUNK_OVERLAP)),
        "top_k": int(_runtime_overrides.get("top_k", s.DEFAULT_TOP_K)),
        "use_sentence_transformers": bool(
            _runtime_overrides.get("use_sentence_transformers", s.USE_SENTENCE_TRANSFORMERS)
        ),
        "use_cross_encoder": bool(
            _runtime_overrides.get("use_cross_encoder", s.USE_CROSS_ENCODER)
        ),
        "has_gemini_key": bool(
            os.environ.get("GEMINI_API_KEY") or s.GEMINI_API_KEY
        ),
        "has_openai_key": bool(
            os.environ.get("OPENAI_API_KEY") or s.OPENAI_API_KEY
        ),
    }


def update_runtime_config(updates: dict) -> dict:
    allowed = {
        "llm_provider",
        "gemini_model",
        "openai_model",
        "openai_base_url",
        "chunk_size",
        "chunk_overlap",
        "top_k",
        "use_sentence_transformers",
        "use_cross_encoder",
    }
    for k, v in updates.items():
        if k in allowed and v is not None:
            _runtime_overrides[k] = v
    return get_effective_config()

import os
import tempfile
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

# Explicitly load .env from backend root into os.environ
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=True)


def _normalize_database_url(url: str) -> str:
    """Normalize Postgres connection URLs for SQLAlchemy 2.0 + psycopg v3."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def _resolve_default_storage_dir() -> Path:
    """Use local ./storage when writable, otherwise fall back to system temp (serverless-safe)."""
    if os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        return Path(tempfile.gettempdir()) / "cognirag_storage"
    candidate = BASE_DIR / "storage"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate
    except OSError:
        return Path(tempfile.gettempdir()) / "cognirag_storage"


DEFAULT_STORAGE_DIR = _resolve_default_storage_dir()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_PATH),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    APP_NAME: str = "AI-Powered RAG Document Intelligence Platform"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # Gemini API
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    # Embedding Provider: "auto", "local", or "gemini"
    EMBEDDING_PROVIDER: str = os.getenv("EMBEDDING_PROVIDER", "auto")
    EMBEDDING_MODEL_NAME: str = os.getenv("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2")
    GEMINI_EMBEDDING_MODEL: str = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
    EMBEDDING_DIMENSION: int = int(os.getenv("EMBEDDING_DIMENSION", "384"))

    # Text Chunking defaults
    CHUNK_SIZE: int = 500  # approximate token/word length
    CHUNK_OVERLAP: int = 100
    TOP_K: int = 4

    # Storage paths
    BASE_DIR: Path = BASE_DIR
    STORAGE_PATH: str = str(DEFAULT_STORAGE_DIR)
    UPLOADS_PATH: str = str(DEFAULT_STORAGE_DIR / "uploads")
    FAISS_INDEX_PATH: str = str(DEFAULT_STORAGE_DIR / "indexes")
    METADATA_PATH: str = str(DEFAULT_STORAGE_DIR / "metadata")

    # Database (SQLite locally, or Neon/Supabase Postgres URL in cloud)
    DATABASE_URL: str = _normalize_database_url(
        os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_STORAGE_DIR / 'rag_app.db'}")
    )

    # Serverless / stateless execution options
    SYNC_INGESTION: bool = bool(os.getenv("VERCEL")) or os.getenv("SYNC_INGESTION", "").lower() in ("1", "true", "yes")
    DELETE_UPLOADED_FILE_AFTER_INGEST: bool = (
        bool(os.getenv("VERCEL"))
        or os.getenv("DELETE_UPLOADED_FILE_AFTER_INGEST", "").lower() in ("1", "true", "yes")
    )

    # CORS
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ]

    # File uploads restrictions
    MAX_UPLOAD_SIZE_MB: int = 25
    ALLOWED_EXTENSIONS: list[str] = [".pdf", ".txt"]

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")


settings = Settings()
settings.DATABASE_URL = _normalize_database_url(settings.DATABASE_URL)

# Ensure directories exist safely (fallback to temp if configured path is read-only)
for _attr in ("STORAGE_PATH", "UPLOADS_PATH", "FAISS_INDEX_PATH", "METADATA_PATH"):
    _path = Path(getattr(settings, _attr))
    try:
        _path.mkdir(parents=True, exist_ok=True)
    except OSError:
        _fallback = Path(tempfile.gettempdir()) / "cognirag_storage" / _path.name
        _fallback.mkdir(parents=True, exist_ok=True)
        setattr(settings, _attr, str(_fallback))

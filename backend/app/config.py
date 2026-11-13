import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

# Explicitly load .env from backend root into os.environ
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=True)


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
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

    # Embedding Model
    EMBEDDING_MODEL_NAME: str = "all-MiniLM-L6-v2"

    # Text Chunking defaults
    CHUNK_SIZE: int = 500  # approximate token/word length
    CHUNK_OVERLAP: int = 100
    TOP_K: int = 4

    # Storage paths
    BASE_DIR: Path = BASE_DIR
    STORAGE_PATH: str = str(BASE_DIR / "storage")
    UPLOADS_PATH: str = str(BASE_DIR / "storage" / "uploads")
    FAISS_INDEX_PATH: str = str(BASE_DIR / "storage" / "indexes")
    METADATA_PATH: str = str(BASE_DIR / "storage" / "metadata")

    # Database
    DATABASE_URL: str = f"sqlite:///{BASE_DIR / 'storage' / 'rag_app.db'}"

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


settings = Settings()

# Ensure directories exist
os.makedirs(settings.STORAGE_PATH, exist_ok=True)
os.makedirs(settings.UPLOADS_PATH, exist_ok=True)
os.makedirs(settings.FAISS_INDEX_PATH, exist_ok=True)
os.makedirs(settings.METADATA_PATH, exist_ok=True)

import threading
from typing import Generator
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, Session

from app.config import settings
from app.database.models import Base
from app.utils.logging import logger

# SQLite connect args for concurrent reads/writes and thread safety
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

_init_lock = threading.Lock()
_db_initialized = False


def init_db() -> None:
    """
    Initializes database tables (SQLite or PostgreSQL) and applies lightweight schema migrations.
    """
    global _db_initialized
    db_kind = "PostgreSQL" if settings.is_postgres else "SQLite"
    logger.info(f"Initializing {db_kind} database tables...")

    if settings.is_postgres:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    Base.metadata.create_all(bind=engine)

    # Safe migration: ensure client_id column exists on conversations table
    try:
        inspector = inspect(engine)
        columns = [col["name"] for col in inspector.get_columns("conversations")]
        if "client_id" not in columns:
            logger.info("Migrating schema: adding client_id column to conversations table...")
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE conversations ADD COLUMN client_id VARCHAR(64)"))
    except Exception as e:
        logger.warning(f"Database schema check notice: {e}")

    _db_initialized = True
    logger.info("Database initialized successfully.")


def ensure_db_initialized() -> None:
    if _db_initialized:
        return
    with _init_lock:
        if not _db_initialized:
            init_db()


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that yields a database session.
    """
    ensure_db_initialized()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

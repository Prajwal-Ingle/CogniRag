from pathlib import Path
from typing import Generator
from sqlalchemy import create_engine, text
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


def init_db() -> None:
    """
    Initializes database tables and applies lightweight schema migrations.
    """
    logger.info("Initializing SQLite database tables...")
    Base.metadata.create_all(bind=engine)

    # Safe migration: ensure client_id column exists on conversations table
    try:
        with engine.connect() as conn:
            result = conn.execute(text("PRAGMA table_info(conversations)"))
            columns = [row[1] for row in result.fetchall()]
            if "client_id" not in columns:
                logger.info("Migrating schema: adding client_id column to conversations table...")
                conn.execute(text("ALTER TABLE conversations ADD COLUMN client_id VARCHAR(64)"))
                conn.commit()
    except Exception as e:
        logger.warning(f"Database schema check notice: {e}")

    logger.info("Database initialized successfully.")


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that yields a database session.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

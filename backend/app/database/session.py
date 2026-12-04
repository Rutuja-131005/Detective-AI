from collections.abc import Generator
from typing import Any, Dict

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def build_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine for PostgreSQL or test SQLite URLs."""
    settings = get_settings()
    url = database_url or settings.database_url

    engine_kwargs: Dict[str, Any] = {
        "pool_pre_ping": True,
        "future": True,
    }

    if url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        engine_kwargs["pool_size"] = settings.db_pool_size
        engine_kwargs["max_overflow"] = settings.db_max_overflow

    return create_engine(url, **engine_kwargs)


engine: Engine = build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection(target_engine: Engine | None = None) -> tuple[bool, str]:
    """Run a lightweight SELECT 1 probe against the configured database."""
    active_engine = target_engine or engine
    try:
        with active_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, active_engine.dialect.name
    except Exception as exc:
        return False, type(exc).__name__

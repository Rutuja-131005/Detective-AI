import logging
from typing import Any

from sqlalchemy import JSON, text
from sqlalchemy.engine import Engine

logger = logging.getLogger("ai_detective.pgvector")

try:
    from pgvector.sqlalchemy import Vector as PgVectorType  # type: ignore[import-not-found]

    PGVECTOR_PACKAGE_INSTALLED = True
except ImportError:
    PgVectorType = None
    PGVECTOR_PACKAGE_INSTALLED = False


def get_embedding_column_type(dimensions: int = 768) -> Any:
    """Return pgvector Vector(dimensions) when installed, otherwise JSON fallback."""
    if PgVectorType is not None:
        return PgVectorType(dimensions)
    return JSON()


def ensure_pgvector_extension(engine: Engine) -> bool:
    """Enable PostgreSQL pgvector extension when running on PostgreSQL and available."""
    if engine.dialect.name != "postgresql":
        return False

    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        return True
    except Exception as exc:  # pragma: no cover - depends on PostgreSQL extension availability
        logger.warning("pgvector extension could not be enabled: %s", type(exc).__name__)
        return False


def is_pgvector_enabled(engine: Engine) -> bool:
    """Check whether the pgvector extension is active in the connected PostgreSQL database."""
    if engine.dialect.name != "postgresql":
        return False

    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            )
            return bool(result.scalar())
    except Exception:
        return False

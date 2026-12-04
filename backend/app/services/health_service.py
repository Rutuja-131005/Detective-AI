from datetime import datetime, timezone

from sqlalchemy.engine import Engine

from app.core.config import Settings
from app.database.pgvector_support import is_pgvector_enabled
from app.database.session import check_database_connection
from app.schemas.health import HealthResponse


def build_health_status(settings: Settings, target_engine: Engine | None = None) -> HealthResponse:
    """Evaluate API and PostgreSQL/pgvector health status."""
    db_connected, dialect = check_database_connection(target_engine)
    pgvector_ready = (
        is_pgvector_enabled(target_engine)
        if db_connected and target_engine is not None
        else False
    )

    return HealthResponse(
        status="ok" if db_connected else "degraded",
        ok=db_connected,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database_connected=db_connected,
        database_dialect=dialect,
        pgvector_enabled=pgvector_ready,
        timestamp=datetime.now(timezone.utc),
    )

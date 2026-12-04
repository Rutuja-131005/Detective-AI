from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.cors import configure_cors
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.database.base import Base
from app.database.pgvector_support import ensure_pgvector_extension
from app.database.session import check_database_connection, engine
from app.models import Case, Contradiction, EvidenceDocument, Suspect, TimelineEvent  # noqa: F401
from app.schemas.health import HealthResponse
from app.services.health_service import build_health_status


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logger = configure_logging(debug=settings.debug)
    connected, dialect = check_database_connection(engine)
    if connected:
        if settings.enable_pgvector:
            ensure_pgvector_extension(engine)
        Base.metadata.create_all(bind=engine)
        logger.info("Connected to %s database and ensured schema tables.", dialect)
    else:
        logger.warning(
            "Database is not reachable at startup (%s). API started in degraded mode.",
            dialect,
        )
    yield


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the AI Detective FastAPI application."""
    settings = settings_override or get_settings()
    configure_logging(debug=settings.debug)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Forensic investigation API for AI Detective built with FastAPI, Pydantic, and SQLAlchemy.",
        lifespan=lifespan,
    )

    configure_cors(app, settings)
    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/health", response_model=HealthResponse, tags=["Health"], summary="Root Health Check")
    def root_health() -> HealthResponse:
        return build_health_status(settings=settings, target_engine=engine)

    return app


app = create_app()

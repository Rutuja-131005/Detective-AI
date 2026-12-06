from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.cors import configure_cors
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import SecurityAndRateLimitMiddleware
from app.database.base import Base
from app.database.pgvector_support import ensure_pgvector_extension
from app.database.session import check_database_connection, engine
from app.models import Case, Contradiction, EvidenceDocument, Suspect, TimelineEvent  # noqa: F401
from app.schemas.health import HealthResponse
from app.services.health_service import build_health_status


def _validate_runtime_security(settings: Settings) -> None:
    if settings.app_env.lower() == "production":
        if settings.jwt_secret_key.startswith("dev-") or len(settings.jwt_secret_key) < 32:
            raise RuntimeError(
                "Insecure JWT_SECRET_KEY in production. Provide a secret key of at least 32 characters."
            )


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logger = configure_logging(debug=settings.debug)
    _validate_runtime_security(settings)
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
        description=(
            "Forensic investigation REST API for AI Detective built with FastAPI, Pydantic v2, "
            "and SQLAlchemy/PostgreSQL. Enforces JWT authentication, case-level access control, "
            "epistemic separation, and explicit PENDING_AI_ENGINE interfaces."
        ),
        openapi_tags=[
            {"name": "Health", "description": "API and PostgreSQL/pgvector connectivity probes."},
            {"name": "Authentication", "description": "User registration, login, logout, and profile."},
            {"name": "Cases", "description": "Case dossier CRUD with ownership and soft delete."},
            {"name": "Suspects", "description": "Case-scoped suspect profiles and alibi tracking."},
            {"name": "Evidence", "description": "Multi-file upload, secure download, and source content inspection."},
            {"name": "Investigations", "description": "Investigation sessions, question submission, and history."},
            {"name": "Timeline", "description": "Chronological event filtering and source evidence resolution."},
            {"name": "Contradictions", "description": "Cross-claim discrepancy review, verification, and notes."},
            {"name": "Reports", "description": "Versioned investigation report generation and export."},
        ],
        lifespan=lifespan,
    )

    configure_cors(app, settings)
    app.add_middleware(SecurityAndRateLimitMiddleware, settings=settings)
    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/health", response_model=HealthResponse, tags=["Health"], summary="Root Health Check")
    def root_health() -> HealthResponse:
        return build_health_status(settings=settings, target_engine=engine)

    return app


app = create_app()

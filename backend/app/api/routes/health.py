from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.health import HealthResponse
from app.services.health_service import build_health_status

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="API and Database Health Check")
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    return build_health_status(settings=settings, target_engine=db.get_bind())

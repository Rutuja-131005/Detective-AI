from fastapi import APIRouter

from app.api.routes import (
    auth,
    cases,
    contradictions,
    evidence,
    health,
    investigations,
    reports,
    retrieval,
    suspects,
    timeline,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(cases.router)
api_router.include_router(suspects.router)
api_router.include_router(evidence.router)
api_router.include_router(investigations.router)
api_router.include_router(timeline.router)
api_router.include_router(contradictions.router)
api_router.include_router(reports.router)
api_router.include_router(retrieval.router)

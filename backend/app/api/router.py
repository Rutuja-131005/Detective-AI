from fastapi import APIRouter

from app.api.routes import cases, evidence, health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(cases.router)
api_router.include_router(evidence.router)

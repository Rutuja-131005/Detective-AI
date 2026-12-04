from datetime import datetime

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    ok: bool
    service: str
    version: str
    environment: str
    database_connected: bool
    database_dialect: str
    pgvector_enabled: bool
    timestamp: datetime

"""Health-check endpoint and response schema."""

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import check_database_connection, get_db

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Health check payload returned by the backend."""

    status: str
    service: str
    environment: str
    database: str


@router.get("/api/health", response_model=HealthResponse)
def health_check(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return service and database readiness status."""
    db_ok = check_database_connection(db)
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        environment=settings.app_env,
        database="connected" if db_ok else "unavailable",
    )

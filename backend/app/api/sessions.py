"""Anonymous session, learning history, and dashboard API endpoints."""

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.rate_limit import SESSION_CREATE_LIMIT, limiter
from app.db.session import get_db
from app.schemas.history import DashboardResponse, HistoryListResponse
from app.schemas.session import SessionResponse
from app.services.dictation_service import (
    get_session_dashboard,
    get_session_history,
)
from app.services.session_service import (
    create_anonymous_session,
    get_session_or_404,
)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(SESSION_CREATE_LIMIT)
def create_session(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> SessionResponse:
    """Create a new anonymous browser learning session (no user account)."""
    session = create_anonymous_session(db)
    return SessionResponse(
        session_id=session.session_id,
        created_at=session.created_at,
        last_active_at=session.last_active_at,
    )


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(session_id: str, db: Session = Depends(get_db)) -> SessionResponse:
    """Retrieve an existing anonymous learning session and refresh last_active_at."""
    session = get_session_or_404(db, session_id, touch=True)
    return SessionResponse(
        session_id=session.session_id,
        created_at=session.created_at,
        last_active_at=session.last_active_at,
    )


@router.get("/{session_id}/history", response_model=HistoryListResponse)
def get_history(
    session_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> HistoryListResponse:
    """Return paginated attempt history for an anonymous learning session."""
    return get_session_history(db, session_id=session_id, page=page, page_size=page_size)


@router.get("/{session_id}/dashboard", response_model=DashboardResponse)
def get_dashboard(
    session_id: str,
    db: Session = Depends(get_db),
) -> DashboardResponse:
    """Return real database progress statistics for an anonymous learning session."""
    return get_session_dashboard(db, session_id=session_id)

"""Anonymous learning session service (no user accounts or authentication)."""

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_session import LearningSession


def validate_session_uuid(session_id: str) -> str:
    """Validate that session_id is a well-formed UUID string."""
    try:
        parsed = uuid.UUID(session_id)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid anonymous session ID format (expected UUID).",
        ) from exc
    return str(parsed)


def create_anonymous_session(db: Session) -> LearningSession:
    """Create and persist a new anonymous browser learning session."""
    now = datetime.now(timezone.utc)
    session = LearningSession(
        session_id=str(uuid.uuid4()),
        created_at=now,
        last_active_at=now,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_session_or_404(db: Session, session_id: str, touch: bool = True) -> LearningSession:
    """Retrieve an anonymous session by UUID and optionally update last_active_at."""
    canonical_id = validate_session_uuid(session_id)
    session = db.scalar(
        select(LearningSession).where(LearningSession.session_id == canonical_id)
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Anonymous learning session not found.",
        )
    if touch:
        session.last_active_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(session)
    return session

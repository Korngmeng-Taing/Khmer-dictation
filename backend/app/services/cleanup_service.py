"""Retention cleanup for anonymous learning sessions."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.learning_session import LearningSession


def delete_expired_sessions(db: Session, retention_days: int) -> int:
    """Delete inactive sessions older than the configured retention period."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    result = db.execute(
        delete(LearningSession).where(LearningSession.last_active_at < cutoff)
    )
    db.commit()
    return int(result.rowcount or 0)

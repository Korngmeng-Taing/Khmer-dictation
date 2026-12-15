"""ExerciseAttempt ORM model."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ExerciseAttempt(Base):
    """Submitted student dictation attempt with CER, accuracy, and error details."""

    __tablename__ = "exercise_attempts"
    __table_args__ = (
        UniqueConstraint("session_id", "client_attempt_id", name="uq_exercise_attempts_session_client_attempt"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("learning_sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exercise_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("exercises.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    client_attempt_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    submitted_answer: Mapped[str] = mapped_column(Text, nullable=False)
    cer: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    error_details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )

    session = relationship("LearningSession", back_populates="attempts")
    exercise = relationship("Exercise", back_populates="attempts")

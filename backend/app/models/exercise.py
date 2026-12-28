"""Exercise ORM model."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Exercise(Base):
    """Khmer dictation exercise (vocabulary word or sentence)."""

    __tablename__ = "exercises"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    exercise_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    reference_text: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_dataset: Mapped[str] = mapped_column(String(200), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(200), nullable=False)
    source_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    audio_file_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("audio_files.id", ondelete="SET NULL", name="fk_exercises_audio_file_id"),
        nullable=True,
        index=True,
    )
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending_review", index=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    category = relationship("Category", back_populates="exercises")
    audio_file = relationship("AudioFile", foreign_keys=[audio_file_id])
    audio_files = relationship(
        "AudioFile",
        primaryjoin="Exercise.id == AudioFile.exercise_id",
        foreign_keys="[AudioFile.exercise_id]",
        viewonly=True,
    )
    tts_jobs = relationship("TTSJob", back_populates="exercise", order_by="TTSJob.created_at")
    attempts = relationship("ExerciseAttempt", back_populates="exercise")

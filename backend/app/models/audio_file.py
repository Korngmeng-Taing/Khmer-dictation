"""AudioFile ORM model."""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class AudioFile(Base):
    """Metadata for pre-generated Khmer TTS audio files stored on disk or MinIO."""

    __tablename__ = "audio_files"
    __table_args__ = (
        UniqueConstraint("exercise_id", "model_version", name="uq_audio_files_exercise_model"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    exercise_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            "exercises.id",
            ondelete="CASCADE",
            use_alter=True,
            name="fk_audio_files_exercise_id",
        ),
        nullable=False,
        index=True,
    )
    model_version: Mapped[str] = mapped_column(
        String(200), nullable=False, default="openbmb/VoxCPM2", index=True
    )
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_format: Mapped[str] = mapped_column(String(20), nullable=False, default="wav")
    duration: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sample_rate: Mapped[int] = mapped_column(Integer, nullable=False, default=44100)
    generation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    exercise = relationship(
        "Exercise",
        foreign_keys=[exercise_id],
        post_update=True,
    )

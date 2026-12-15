"""Add asynchronous TTS jobs for web-created exercises."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_admin_tts_jobs"
down_revision: Union[str, None] = "0002_idempotent_attempts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tts_jobs",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("exercise_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("voice_id", sa.String(length=100), nullable=False),
        sa.Column("model_version", sa.String(length=200), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercises.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tts_jobs_exercise_id", "tts_jobs", ["exercise_id"])
    op.create_index("ix_tts_jobs_status", "tts_jobs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_tts_jobs_status", table_name="tts_jobs")
    op.drop_index("ix_tts_jobs_exercise_id", table_name="tts_jobs")
    op.drop_table("tts_jobs")

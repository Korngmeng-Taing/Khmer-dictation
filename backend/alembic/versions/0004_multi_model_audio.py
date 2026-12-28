"""Allow multiple TTS model audio files per exercise."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_multi_model_audio"
down_revision: Union[str, None] = "0003_admin_tts_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "audio_files",
        sa.Column(
            "model_version",
            sa.String(length=200),
            nullable=False,
            server_default="openbmb/VoxCPM2",
        ),
    )
    op.drop_index("ix_audio_files_exercise_id", table_name="audio_files")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "ALTER TABLE audio_files DROP CONSTRAINT IF EXISTS audio_files_exercise_id_key"
        )
    op.create_index("ix_audio_files_exercise_id", "audio_files", ["exercise_id"], unique=False)
    op.create_index("ix_audio_files_model_version", "audio_files", ["model_version"], unique=False)
    op.create_unique_constraint(
        "uq_audio_files_exercise_model",
        "audio_files",
        ["exercise_id", "model_version"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_audio_files_exercise_model", "audio_files", type_="unique")
    op.drop_index("ix_audio_files_model_version", table_name="audio_files")
    op.drop_index("ix_audio_files_exercise_id", table_name="audio_files")
    op.create_index("ix_audio_files_exercise_id", "audio_files", ["exercise_id"], unique=True)
    op.drop_column("audio_files", "model_version")

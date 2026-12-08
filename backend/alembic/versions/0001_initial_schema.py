"""Initial KhmerDictation schema (no users table in MVP).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-06
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("display_name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_categories_name", "categories", ["name"], unique=True)

    op.create_table(
        "audio_files",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("exercise_id", sa.String(length=64), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("file_format", sa.String(length=20), nullable=False),
        sa.Column("duration", sa.Float(), nullable=False),
        sa.Column("sample_rate", sa.Integer(), nullable=False),
        sa.Column("generation_status", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exercise_id"),
    )
    op.create_index(
        "ix_audio_files_exercise_id", "audio_files", ["exercise_id"], unique=True
    )
    op.create_index(
        "ix_audio_files_generation_status",
        "audio_files",
        ["generation_status"],
        unique=False,
    )

    op.create_table(
        "exercises",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("exercise_type", sa.String(length=20), nullable=False),
        sa.Column("reference_text", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(length=20), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("source_dataset", sa.String(length=200), nullable=False),
        sa.Column("source_record_id", sa.String(length=200), nullable=False),
        sa.Column("source_metadata", sa.JSON(), nullable=False),
        sa.Column("audio_file_id", sa.String(length=64), nullable=True),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["audio_file_id"],
            ["audio_files.id"],
            name="fk_exercises_audio_file_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_exercises_exercise_type", "exercises", ["exercise_type"])
    op.create_index("ix_exercises_difficulty", "exercises", ["difficulty"])
    op.create_index("ix_exercises_category_id", "exercises", ["category_id"])
    op.create_index("ix_exercises_audio_file_id", "exercises", ["audio_file_id"])
    op.create_index("ix_exercises_review_status", "exercises", ["review_status"])
    op.create_index("ix_exercises_is_active", "exercises", ["is_active"])

    op.create_foreign_key(
        "fk_audio_files_exercise_id",
        "audio_files",
        "exercises",
        ["exercise_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.create_table(
        "learning_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("future_account_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_active_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id"),
    )
    op.create_index(
        "ix_learning_sessions_session_id",
        "learning_sessions",
        ["session_id"],
        unique=True,
    )

    op.create_table(
        "exercise_attempts",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("exercise_id", sa.String(length=64), nullable=False),
        sa.Column("submitted_answer", sa.Text(), nullable=False),
        sa.Column("cer", sa.Float(), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=False),
        sa.Column("error_details", sa.JSON(), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["learning_sessions.session_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["exercise_id"], ["exercises.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_exercise_attempts_session_id", "exercise_attempts", ["session_id"]
    )
    op.create_index(
        "ix_exercise_attempts_exercise_id", "exercise_attempts", ["exercise_id"]
    )
    op.create_index(
        "ix_exercise_attempts_submitted_at", "exercise_attempts", ["submitted_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_exercise_attempts_submitted_at", table_name="exercise_attempts")
    op.drop_index("ix_exercise_attempts_exercise_id", table_name="exercise_attempts")
    op.drop_index("ix_exercise_attempts_session_id", table_name="exercise_attempts")
    op.drop_table("exercise_attempts")

    op.drop_index("ix_learning_sessions_session_id", table_name="learning_sessions")
    op.drop_table("learning_sessions")

    op.drop_constraint("fk_audio_files_exercise_id", "audio_files", type_="foreignkey")
    op.drop_index("ix_exercises_is_active", table_name="exercises")
    op.drop_index("ix_exercises_review_status", table_name="exercises")
    op.drop_index("ix_exercises_audio_file_id", table_name="exercises")
    op.drop_index("ix_exercises_category_id", table_name="exercises")
    op.drop_index("ix_exercises_difficulty", table_name="exercises")
    op.drop_index("ix_exercises_exercise_type", table_name="exercises")
    op.drop_table("exercises")

    op.drop_index("ix_audio_files_generation_status", table_name="audio_files")
    op.drop_index("ix_audio_files_exercise_id", table_name="audio_files")
    op.drop_table("audio_files")

    op.drop_index("ix_categories_name", table_name="categories")
    op.drop_table("categories")

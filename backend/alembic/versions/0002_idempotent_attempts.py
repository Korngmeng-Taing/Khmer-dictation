"""Add client idempotency keys for dictation attempts."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_idempotent_attempts"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "exercise_attempts",
        sa.Column("client_attempt_id", sa.String(length=128), nullable=True),
    )
    op.create_unique_constraint(
        "uq_exercise_attempts_session_client_attempt",
        "exercise_attempts",
        ["session_id", "client_attempt_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_exercise_attempts_session_client_attempt",
        "exercise_attempts",
        type_="unique",
    )
    op.drop_column("exercise_attempts", "client_attempt_id")

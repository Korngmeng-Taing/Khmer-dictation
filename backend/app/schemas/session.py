"""Schemas for anonymous learning sessions."""

from datetime import datetime

from pydantic import BaseModel, Field


class SessionResponse(BaseModel):
    """Anonymous learning session metadata (not an authenticated account)."""

    session_id: str
    created_at: datetime
    last_active_at: datetime
    is_authenticated: bool = Field(default=False)
    privacy_notice: str = Field(
        default=(
            "Progress is stored for this anonymous browser session and is not "
            "linked to a personal account."
        )
    )

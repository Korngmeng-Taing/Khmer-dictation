"""Schemas for learning history and progress dashboard statistics."""

from datetime import datetime

from pydantic import BaseModel


class AttemptHistoryItem(BaseModel):
    """Single historical dictation attempt."""

    attempt_id: str
    exercise_id: str
    exercise_type: str
    difficulty: str
    category: str
    category_display_name: str
    submitted_answer: str
    reference_text: str
    cer: float
    accuracy: float
    submitted_at: datetime


class HistoryListResponse(BaseModel):
    """Paginated attempt history for an anonymous learning session."""

    session_id: str
    items: list[AttemptHistoryItem]
    total: int
    page: int
    page_size: int


class DifficultyProgress(BaseModel):
    """Aggregated accuracy and attempt count by difficulty level."""

    difficulty: str
    attempts: int
    average_accuracy: float


class CategoryProgress(BaseModel):
    """Aggregated accuracy and attempt count by category."""

    category: str
    display_name: str
    attempts: int
    average_accuracy: float


class ActivityPoint(BaseModel):
    """Chronological attempt performance point for progress charts."""

    attempt_id: str
    submitted_at: datetime
    accuracy: float
    cer: float
    difficulty: str
    category: str


class DashboardResponse(BaseModel):
    """Aggregated learning statistics derived from real database attempts."""

    session_id: str
    total_attempts: int
    completed_exercises: int
    average_accuracy: float
    highest_accuracy: float
    accuracy_by_difficulty: list[DifficultyProgress]
    accuracy_by_category: list[CategoryProgress]
    recent_attempts: list[AttemptHistoryItem]
    activity_over_time: list[ActivityPoint]

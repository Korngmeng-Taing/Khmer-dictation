"""Schemas for dictation submission and Khmer spelling evaluation results."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DictationSubmitRequest(BaseModel):
    """Payload submitted by a student for dictation evaluation."""

    session_id: str = Field(min_length=8, max_length=64)
    exercise_id: str = Field(min_length=2, max_length=64)
    submitted_answer: str = Field(max_length=2000)
    client_attempt_id: str | None = Field(default=None, min_length=8, max_length=128)


class DictationSubmitResponse(BaseModel):
    """Evaluation feedback returned after saving the attempt."""

    attempt_id: str
    session_id: str
    exercise_id: str
    exercise_type: str
    difficulty: str
    category: str
    reference_text: str
    submitted_answer: str
    normalized_reference: str
    normalized_answer: str
    reference_length: int
    substitutions: int
    deletions: int
    insertions: int
    cer: float
    accuracy: float
    error_details: dict[str, Any]
    meaning: str | None = None
    submitted_at: datetime

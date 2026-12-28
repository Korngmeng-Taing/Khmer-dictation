"""Schemas for categories and student-facing exercises (no reference_text exposed)."""

from typing import Any

from pydantic import BaseModel, Field


class CategoryResponse(BaseModel):
    """Category item with active exercise count."""

    id: int
    name: str
    display_name: str
    description: str | None = None
    exercise_count: int = 0


class TTSModelResponse(BaseModel):
    """Selectable TTS voice/model metadata."""

    id: str
    label: str
    backend: str = "voxcpm2"
    is_default: bool = False


class ExerciseAudioVariantResponse(BaseModel):
    """Generated audio variant available for an exercise."""

    model_id: str
    label: str
    audio_url: str
    duration: float | None = None
    is_default: bool = False


class ExercisePublicResponse(BaseModel):
    """Student-facing exercise payload without reference_text prior to submission."""

    id: str
    exercise_type: str
    difficulty: str
    category: str
    category_display_name: str
    audio_url: str | None = None
    audio_available: bool = False
    duration: float | None = None
    source_dataset: str
    topic: str | None = None
    subtopic: str | None = None
    definition: str | None = None
    available_models: list[ExerciseAudioVariantResponse] = Field(default_factory=list)


class ExerciseListResponse(BaseModel):
    """Paginated list of student-facing exercises."""

    items: list[ExercisePublicResponse]
    total: int
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    filters_applied: dict[str, Any] = Field(default_factory=dict)

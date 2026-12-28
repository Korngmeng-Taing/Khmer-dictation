"""Admin exercise and TTS job schemas."""

from datetime import datetime

from pydantic import BaseModel, Field


class AdminExerciseCreate(BaseModel):
    exercise_type: str = Field(pattern="^(vocabulary|sentence)$")
    reference_text: str = Field(min_length=1, max_length=2000)
    meaning: str | None = Field(default=None, max_length=1000)
    difficulty: str = Field(pattern="^(beginner|intermediate|advanced)$")
    topic: str | None = Field(default=None, max_length=100)


class AdminExerciseUpdate(AdminExerciseCreate):
    pass


class AdminExerciseResponse(BaseModel):
    id: str
    exercise_type: str
    reference_text: str
    difficulty: str
    category: str
    category_display_name: str
    meaning: str | None = None
    review_status: str
    is_active: bool
    audio_status: str
    audio_url: str | None = None
    audio_duration: float | None = None
    audio_sample_rate: int | None = None
    audio_format: str | None = None
    model_name: str | None = None
    tts_job_id: str | None = None
    tts_job_status: str | None = None
    tts_started_at: datetime | None = None
    tts_completed_at: datetime | None = None
    tts_generation_seconds: float | None = None
    tts_error: str | None = None
    available_models: list[str] = Field(default_factory=list)


class AudioDiagnosticsResponse(BaseModel):
    """Real, measured diagnostics for one exercise's stored audio."""

    exercise_id: str
    audio_status: str
    model_name: str | None = None
    generation_status: str | None = None
    generation_started_at: datetime | None = None
    generation_completed_at: datetime | None = None
    generation_seconds: float | None = None
    storage_location: str | None = None
    storage_available: bool = False
    storage_error: str | None = None
    file_size: int | None = None
    duration: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    audio_format: str | None = None
    validation_status: str = "unavailable"
    validation_issues: list[str] = Field(default_factory=list)
    peak_amplitude: float | None = None
    rms_energy: float | None = None
    is_silent: bool | None = None


class TTSJobResponse(BaseModel):
    id: str
    exercise_id: str
    status: str
    voice_id: str
    model_version: str
    error_message: str | None = None
    created_at: datetime

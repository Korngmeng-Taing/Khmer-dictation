"""Categories, exercises, and audio streaming endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.exercise import (
    CategoryResponse,
    ExerciseListResponse,
    ExercisePublicResponse,
    TTSModelResponse,
)
from app.services.exercise_service import (
    get_active_exercise_or_404,
    get_random_exercise,
    list_categories,
    list_exercises,
    resolve_audio_path,
    select_exercise_audio_file,
    to_public_exercise,
)
from app.services.tts_models import discover_tts_models

router = APIRouter(tags=["exercises"])


@router.get("/api/categories", response_model=list[CategoryResponse])
def read_categories(db: Session = Depends(get_db)) -> list[CategoryResponse]:
    """List exercise categories and active exercise counts."""
    return list_categories(db)


@router.get("/api/exercises", response_model=ExerciseListResponse)
def read_exercises(
    exercise_type: str | None = Query(
        default=None, pattern="^(vocabulary|sentence)$"
    ),
    difficulty: str | None = Query(
        default=None, pattern="^(beginner|intermediate|advanced)$"
    ),
    category: str | None = Query(default=None, min_length=1, max_length=100),
    audio_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExerciseListResponse:
    """List active exercises with optional filters (reference_text omitted)."""
    items, total, total_pages = list_exercises(
        db=db,
        audio_dir=settings.resolved_audio_dir,
        exercise_type=exercise_type,
        difficulty=difficulty,
        category=category,
        audio_only=audio_only,
        page=page,
        page_size=page_size,
    )
    return ExerciseListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        filters_applied={
            "exercise_type": exercise_type,
            "difficulty": difficulty,
            "category": category,
            "audio_only": audio_only,
        },
    )


@router.get("/api/exercises/random", response_model=ExercisePublicResponse)
def read_random_exercise(
    exercise_type: str | None = Query(
        default=None, pattern="^(vocabulary|sentence)$"
    ),
    difficulty: str | None = Query(
        default=None, pattern="^(beginner|intermediate|advanced)$"
    ),
    category: str | None = Query(default=None, min_length=1, max_length=100),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExercisePublicResponse:
    """Return one random active exercise matching filters (reference_text omitted)."""
    return get_random_exercise(
        db=db,
        audio_dir=settings.resolved_audio_dir,
        exercise_type=exercise_type,
        difficulty=difficulty,
        category=category,
    )


@router.get("/api/exercises/{exercise_id}", response_model=ExercisePublicResponse)
def read_exercise(
    exercise_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExercisePublicResponse:
    """Fetch a single active exercise without exposing reference_text."""
    exercise = get_active_exercise_or_404(db, exercise_id)
    return to_public_exercise(exercise, settings.resolved_audio_dir)


@router.get("/api/tts-models", response_model=list[TTSModelResponse])
def read_tts_models(settings: Settings = Depends(get_settings)) -> list[TTSModelResponse]:
    """List available TTS voice/model options configured on the server."""
    models = discover_tts_models(
        models_dir=settings.resolved_models_dir,
        default_model_id=settings.default_tts_model,
    )
    return [
        TTSModelResponse(
            id=m.id,
            label=m.label,
            backend=m.backend,
            is_default=m.is_default,
        )
        for m in models
    ]


@router.get("/api/audio/{exercise_id}")
def stream_exercise_audio(
    exercise_id: str,
    model: str | None = Query(default=None, min_length=1, max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Stream pre-generated WAV audio file for an active exercise."""
    exercise = get_active_exercise_or_404(db, exercise_id)
    audio_file = select_exercise_audio_file(exercise, model)
    if model and audio_file is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audio file not available for model '{model}'.",
        )
    audio_path = (
        None
        if model and audio_file and audio_file.file_path.startswith("s3://")
        else resolve_audio_path(settings.resolved_audio_dir, exercise.id, audio_file)
    )
    # Keep this consistent with `audio_available` in the exercise payload:
    # a file on disk only counts when its record is marked generated.
    if audio_path is None or (
        audio_file is not None and audio_file.generation_status != "generated"
    ):
        if (
            audio_file
            and audio_file.file_path.startswith("s3://")
            and audio_file.generation_status == "generated"
        ):
            # Stream through the backend: a presigned MinIO URL points at the
            # internal Docker hostname and cannot be reached by the browser.
            from app.services.object_storage import get_audio_object_bytes

            try:
                payload = get_audio_object_bytes(audio_file.file_path)
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Audio storage is temporarily unavailable.",
                ) from exc
            return Response(
                content=payload,
                media_type="audio/wav",
                headers={"Content-Disposition": f'inline; filename="{exercise.id}.wav"'},
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio file not available for this exercise.",
        )
    return FileResponse(
        path=audio_path,
        media_type="audio/wav",
        filename=f"{exercise.id}.wav",
        content_disposition_type="inline",
    )

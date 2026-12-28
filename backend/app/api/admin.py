"""Protected admin CRUD and TTS job endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.admin_auth import require_admin
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.category import Category
from app.models.exercise import Exercise
from app.models.tts_job import TTSJob
from app.schemas.admin import (
    AdminExerciseCreate,
    AdminExerciseResponse,
    AdminExerciseUpdate,
    AudioDiagnosticsResponse,
    TTSJobResponse,
)
from app.services.audio_validation import analyze_wav_bytes
from app.services.exercise_service import resolve_audio_path, select_exercise_audio_file
from app.services.object_storage import get_audio_object_bytes, stat_audio_object

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _category(db: Session, name: str) -> Category:
    slug = "-".join(name.strip().lower().split())
    found = db.scalar(select(Category).where(Category.name == slug))
    if found:
        return found
    found = Category(name=slug, display_name=name.strip().title(), description=None)
    db.add(found)
    db.flush()
    return found


def _generation_seconds(job: TTSJob | None) -> float | None:
    if not job or not job.started_at or not job.completed_at:
        return None
    return round((job.completed_at - job.started_at).total_seconds(), 2)


def _latest_job(exercise: Exercise) -> TTSJob | None:
    jobs = list(getattr(exercise, "tts_jobs", []) or [])
    if not jobs:
        return None
    for job in reversed(jobs):
        if job.status == "generating":
            return job
    return jobs[-1]


def _invalidate_audio(exercise: Exercise) -> str | None:
    """Mark existing audio stale after a text edit or new generation request.

    Returns the previous status so a failed queue attempt can be rolled back.
    """
    audio = exercise.audio_file
    if audio is None:
        return None
    previous = audio.generation_status
    if previous != "stale":
        audio.generation_status = "stale"
    return previous


def _read_stored_audio(
    exercise: Exercise, audio, settings: Settings, *, allow_fallback_name: bool = True
) -> tuple[bytes | None, bool, int | None, str | None]:
    """Return (payload, storage_available, size, error) for one audio record."""
    local_path = (
        None
        if not allow_fallback_name and audio.file_path.startswith("s3://")
        else resolve_audio_path(settings.resolved_audio_dir, exercise.id, audio)
    )
    if local_path is not None:
        try:
            payload = local_path.read_bytes()
        except OSError as exc:
            return None, False, None, f"local_read_error: {exc}"
        return payload, True, len(payload), None

    if audio.file_path.startswith("s3://"):
        exists, size, storage_error = stat_audio_object(audio.file_path)
        if not exists:
            return None, False, size, storage_error
        try:
            payload = get_audio_object_bytes(audio.file_path)
        except Exception as exc:
            return None, False, size, f"{type(exc).__name__}: {exc}"
        return payload, True, size, None

    return None, False, None, "unsupported_storage_path"


def _available_models(exercise: Exercise) -> list[str]:
    models: list[str] = []
    seen: set[str] = set()
    candidates = list(getattr(exercise, "audio_files", []) or [])
    if exercise.audio_file is not None and all(
        item.id != exercise.audio_file.id for item in candidates
    ):
        candidates.insert(0, exercise.audio_file)
    for af in candidates:
        if af.generation_status != "generated":
            continue
        model_id = af.model_version or "openbmb/VoxCPM2"
        if model_id not in seen:
            seen.add(model_id)
            models.append(model_id)
    return models


def _latest_job_for_model(exercise: Exercise, model: str | None) -> TTSJob | None:
    jobs = list(getattr(exercise, "tts_jobs", []) or [])
    if not jobs:
        return None
    if not model:
        return jobs[-1]
    for job in reversed(jobs):
        mv = job.model_version or ""
        if mv == model or mv.startswith(f"{model} "):
            return job
    return None


def _response(exercise: Exercise) -> AdminExerciseResponse:
    meta = exercise.source_metadata or {}
    audio = exercise.audio_file
    job = _latest_job(exercise)
    return AdminExerciseResponse(
        id=exercise.id,
        exercise_type=exercise.exercise_type,
        reference_text=exercise.reference_text,
        difficulty=exercise.difficulty,
        category=exercise.category.name,
        category_display_name=exercise.category.display_name,
        meaning=meta.get("meaning_km") if exercise.exercise_type == "vocabulary" else None,
        review_status=exercise.review_status,
        is_active=exercise.is_active,
        audio_status=audio.generation_status if audio else "not_generated",
        audio_url=f"/api/admin/exercises/{exercise.id}/audio" if audio and audio.generation_status == "generated" else None,
        audio_duration=audio.duration if audio else None,
        audio_sample_rate=audio.sample_rate if audio else None,
        audio_format=audio.file_format if audio else None,
        model_name=job.model_version if job else None,
        tts_job_id=job.id if job else None,
        tts_job_status=job.status if job else None,
        tts_started_at=job.started_at if job else None,
        tts_completed_at=job.completed_at if job else None,
        tts_generation_seconds=_generation_seconds(job),
        tts_error=job.error_message if job and job.status == "failed" else None,
        available_models=_available_models(exercise),
    )


def _load(db: Session, exercise_id: str) -> Exercise:
    exercise = db.scalar(
        select(Exercise)
        .options(
            joinedload(Exercise.category),
            joinedload(Exercise.audio_file),
            selectinload(Exercise.audio_files),
        )
        .where(Exercise.id == exercise_id)
    )
    if not exercise:
        raise HTTPException(status_code=404, detail="Exercise not found.")
    return exercise


@router.get("/exercises", response_model=list[AdminExerciseResponse])
def list_admin_exercises(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Exercise)
        .options(
            joinedload(Exercise.category),
            joinedload(Exercise.audio_file),
            selectinload(Exercise.audio_files),
        )
        .order_by(Exercise.created_at.desc())
    ).all()
    return [_response(item) for item in rows]


@router.get("/exercises/{exercise_id}", response_model=AdminExerciseResponse)
def get_admin_exercise(exercise_id: str, db: Session = Depends(get_db)):
    """Return one exercise (including unpublished drafts) for admin polling."""
    return _response(_load(db, exercise_id))


@router.get("/exercises/{exercise_id}/audio")
def get_admin_exercise_audio(
    exercise_id: str,
    model: str | None = Query(default=None, min_length=1, max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Authenticated preview of generated audio, including unpublished exercises.

    Audio is streamed through the backend instead of redirecting to a MinIO
    presigned URL, because the presigned host (`minio:9000`) is only reachable
    inside the Docker network, not from the browser.
    """
    exercise = _load(db, exercise_id)
    audio = select_exercise_audio_file(exercise, model)
    if not audio or audio.generation_status != "generated":
        detail = (
            f"Generated audio not available for model '{model}'."
            if model
            else "Generated audio not available for this exercise."
        )
        raise HTTPException(status_code=404, detail=detail)

    local_path = (
        None
        if model and audio.file_path.startswith("s3://")
        else resolve_audio_path(settings.resolved_audio_dir, exercise.id, audio)
    )
    if local_path is not None:
        return FileResponse(
            path=local_path,
            media_type="audio/wav",
            filename=f"{exercise.id}.wav",
            content_disposition_type="inline",
            headers={"Cache-Control": "no-store"},
        )

    if audio.file_path.startswith("s3://"):
        exists, _, storage_error = stat_audio_object(audio.file_path)
        if not exists:
            if storage_error == "not_found":
                raise HTTPException(status_code=404, detail="Audio object is missing from storage.")
            raise HTTPException(status_code=503, detail="Audio storage is unavailable.")
        try:
            payload = get_audio_object_bytes(audio.file_path)
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail=f"Audio storage is unavailable: {type(exc).__name__}",
            ) from exc
        return Response(
            content=payload,
            media_type="audio/wav",
            headers={
                "Content-Disposition": f'inline; filename="{exercise.id}.wav"',
                "Cache-Control": "no-store",
            },
        )

    raise HTTPException(status_code=404, detail="Audio file is missing from storage.")


@router.get("/exercises/{exercise_id}/audio/diagnostics", response_model=AudioDiagnosticsResponse)
def get_admin_audio_diagnostics(
    exercise_id: str,
    model: str | None = Query(default=None, min_length=1, max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Measure the stored WAV instead of trusting the `generated` status alone."""
    exercise = _load(db, exercise_id)
    audio = select_exercise_audio_file(exercise, model)
    job = _latest_job_for_model(exercise, model)

    diagnostics = AudioDiagnosticsResponse(
        exercise_id=exercise.id,
        audio_status=audio.generation_status if audio else "not_generated",
        model_name=(job.model_version if job else (audio.model_version if audio else model)),
        generation_status=job.status if job else None,
        generation_started_at=job.started_at if job else None,
        generation_completed_at=job.completed_at if job else None,
        generation_seconds=_generation_seconds(job),
    )
    if not audio:
        diagnostics.validation_status = "missing"
        diagnostics.validation_issues = ["no_audio_record"]
        return diagnostics

    diagnostics.storage_location = audio.file_path
    diagnostics.audio_format = audio.file_format

    payload, storage_available, file_size, storage_error = _read_stored_audio(
        exercise, audio, settings, allow_fallback_name=not bool(model)
    )
    diagnostics.storage_available = storage_available
    diagnostics.file_size = file_size
    diagnostics.storage_error = storage_error

    if payload is None:
        if diagnostics.storage_error == "not_found":
            diagnostics.validation_status = "missing"
        elif diagnostics.storage_error:
            diagnostics.validation_status = "unavailable"
        else:
            diagnostics.validation_status = "missing"
        diagnostics.validation_issues = [diagnostics.storage_error] if diagnostics.storage_error else ["audio_unavailable"]
        return diagnostics

    analysis = analyze_wav_bytes(payload)
    diagnostics.duration = analysis.duration
    diagnostics.sample_rate = analysis.sample_rate
    diagnostics.channels = analysis.channels
    diagnostics.peak_amplitude = analysis.peak_amplitude
    diagnostics.rms_energy = analysis.rms_energy
    diagnostics.is_silent = analysis.is_silent
    diagnostics.validation_status = analysis.status
    diagnostics.validation_issues = analysis.issues
    if analysis.sample_width:
        diagnostics.audio_format = f"wav/pcm{analysis.sample_width * 8}"
    return diagnostics


@router.post("/exercises", response_model=AdminExerciseResponse, status_code=201)
def create_admin_exercise(payload: AdminExerciseCreate, db: Session = Depends(get_db)):
    category = _category(db, "general")
    meta = {
        "meaning_km": payload.meaning if payload.exercise_type == "vocabulary" else None,
        "topic": payload.topic,
    }
    exercise = Exercise(
        id=f"admin_{uuid.uuid4().hex[:16]}", exercise_type=payload.exercise_type,
        reference_text=payload.reference_text.strip(), difficulty=payload.difficulty,
        category_id=category.id, source_dataset="admin_web", source_record_id=uuid.uuid4().hex,
        source_metadata={key: value for key, value in meta.items() if value},
        review_status="draft", is_active=False,
    )
    db.add(exercise)
    db.commit()
    return _response(_load(db, exercise.id))


@router.patch("/exercises/{exercise_id}", response_model=AdminExerciseResponse)
def update_admin_exercise(exercise_id: str, payload: AdminExerciseUpdate, db: Session = Depends(get_db)):
    exercise = _load(db, exercise_id)
    new_text = payload.reference_text.strip()
    audio_inputs_changed = (
        exercise.exercise_type != payload.exercise_type
        or exercise.reference_text != new_text
    )
    exercise.exercise_type = payload.exercise_type
    exercise.reference_text = new_text
    exercise.difficulty = payload.difficulty
    if audio_inputs_changed:
        _invalidate_audio(exercise)
    metadata = dict(exercise.source_metadata or {})
    metadata.pop("en_translate", None)
    metadata.pop("definition", None)
    if payload.exercise_type == "vocabulary" and payload.meaning:
        metadata["meaning_km"] = payload.meaning
    else:
        metadata.pop("meaning_km", None)
    if payload.topic:
        metadata["topic"] = payload.topic
    exercise.source_metadata = metadata
    exercise.review_status = "draft"
    exercise.is_active = False
    db.commit()
    return _response(_load(db, exercise.id))


@router.delete("/exercises/{exercise_id}", status_code=204)
def archive_admin_exercise(exercise_id: str, db: Session = Depends(get_db)):
    exercise = _load(db, exercise_id)
    exercise.is_active = False
    exercise.review_status = "archived"
    db.commit()


@router.post("/exercises/{exercise_id}/generate-audio", response_model=TTSJobResponse, status_code=202)
def generate_audio(
    exercise_id: str,
    model: str | None = Query(default=None, min_length=1, max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    exercise = _load(db, exercise_id)
    if exercise.review_status == "archived":
        raise HTTPException(status_code=409, detail="Archived exercises cannot generate audio.")
    requested_model = (model or "").strip() or None
    effective_model = requested_model or settings.default_tts_model
    for existing_job in reversed(getattr(exercise, "tts_jobs", []) or []):
        if existing_job.status not in {"queued", "generating"}:
            continue
        mv = existing_job.model_version or ""
        if (
            mv == effective_model
            or mv.startswith(f"{effective_model} ")
            or (requested_model is None and mv == "pending")
        ):
            return TTSJobResponse.model_validate(existing_job, from_attributes=True)

    is_secondary = bool(
        requested_model
        and exercise.audio_file is not None
        and exercise.audio_file.model_version != requested_model
    )
    target_audio = select_exercise_audio_file(exercise, requested_model)
    previous_audio_status: str | None = None
    if target_audio is not None:
        previous_audio_status = target_audio.generation_status
        if previous_audio_status != "stale":
            target_audio.generation_status = "stale"
    job = TTSJob(
        id=f"tts_{uuid.uuid4().hex[:16]}",
        exercise_id=exercise.id,
        status="queued",
        voice_id="pending",
        model_version=requested_model or "pending",
    )
    if not is_secondary:
        exercise.review_status = "pending_audio"
    db.add(job)
    db.commit()
    try:
        from redis import Redis
        Redis.from_url(settings.redis_url, decode_responses=True).rpush("khmerdictation:tts", job.id)
    except Exception as exc:
        job.status = "failed"
        job.error_message = f"Unable to queue TTS job: {exc}"
        if target_audio is not None and previous_audio_status:
            target_audio.generation_status = previous_audio_status
        db.commit()
        raise HTTPException(status_code=503, detail="TTS worker queue is unavailable.") from exc
    return TTSJobResponse.model_validate(job, from_attributes=True)


@router.post("/exercises/{exercise_id}/approve", response_model=AdminExerciseResponse)
def approve_admin_exercise(
    exercise_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    exercise = _load(db, exercise_id)
    audio = exercise.audio_file
    if not audio or audio.generation_status != "generated":
        raise HTTPException(status_code=409, detail="Generated audio is required before approval.")
    job = _latest_job(exercise)
    if job and job.status in {"queued", "generating"}:
        raise HTTPException(
            status_code=409,
            detail="Wait for the current voice generation job to finish before approval.",
        )

    payload, _, _, storage_error = _read_stored_audio(exercise, audio, settings)
    if payload is None:
        if storage_error == "not_found":
            raise HTTPException(status_code=409, detail="Audio object is missing from storage.")
        raise HTTPException(status_code=503, detail="Audio storage is unavailable.")
    analysis = analyze_wav_bytes(payload)
    if not analysis.is_valid:
        raise HTTPException(
            status_code=409,
            detail="Generated audio failed validation: " + ", ".join(analysis.issues),
        )
    # Keep stored metadata in sync with the audio that was actually approved.
    audio.duration = analysis.duration
    audio.sample_rate = analysis.sample_rate
    exercise.review_status = "approved"
    exercise.is_active = True
    db.commit()
    return _response(_load(db, exercise.id))


@router.post("/exercises/{exercise_id}/reject", response_model=AdminExerciseResponse)
def reject_admin_exercise(exercise_id: str, db: Session = Depends(get_db)):
    exercise = _load(db, exercise_id)
    exercise.review_status = "rejected"
    exercise.is_active = False
    db.commit()
    return _response(_load(db, exercise.id))

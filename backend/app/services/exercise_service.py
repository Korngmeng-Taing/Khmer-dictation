"""Exercise, category, and audio file lookup services."""

from __future__ import annotations

import math
import time
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.audio_file import AudioFile
from app.models.category import Category
from app.models.exercise import Exercise
from app.schemas.exercise import CategoryResponse, ExercisePublicResponse
from app.services.object_storage import stat_audio_object

# Avoid one MinIO round-trip per exercise on every list request while still
# noticing a deleted object within a short window.
_STORAGE_CACHE: dict[str, tuple[float, bool]] = {}
_STORAGE_CACHE_TTL_SECONDS = 30.0


def _object_audio_available(file_path: str) -> bool:
    now = time.monotonic()
    cached = _STORAGE_CACHE.get(file_path)
    if cached and now - cached[0] < _STORAGE_CACHE_TTL_SECONDS:
        return cached[1]
    try:
        exists, _, _ = stat_audio_object(file_path)
    except Exception:
        exists = False
    _STORAGE_CACHE[file_path] = (now, exists)
    return exists


def resolve_audio_path(
    audio_dir: Path,
    exercise_id: str,
    audio_file: AudioFile | None = None,
) -> Path | None:
    """Resolve safe local WAV path if the generated audio file exists on disk."""
    candidates: list[Path] = []
    if audio_file is not None and audio_file.file_path:
        raw_path = Path(audio_file.file_path)
        candidates.append(audio_dir / raw_path.name)
        if not raw_path.is_absolute():
            candidates.append(audio_dir.parent.parent / raw_path)
    candidates.append(audio_dir / f"{exercise_id}.wav")

    try:
        base_resolved = audio_dir.resolve()
    except OSError:
        return None
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if (resolved == base_resolved or base_resolved in resolved.parents) and resolved.is_file():
            return resolved
    return None


def to_public_exercise(exercise: Exercise, audio_dir: Path) -> ExercisePublicResponse:
    """Map Exercise ORM object to student-facing DTO without reference_text."""
    af = exercise.audio_file
    disk_path = resolve_audio_path(audio_dir, exercise.id, af)
    object_audio = bool(
        af
        and af.file_path.startswith("s3://")
        and _object_audio_available(af.file_path)
    )
    audio_ok = (disk_path is not None or object_audio) and (
        af is None or af.generation_status == "generated"
    )
    meta = exercise.source_metadata or {}
    definition = (
        meta.get("hint")
        or (
            meta.get("meaning_km")
            or meta.get("definition")
            if exercise.exercise_type == "vocabulary"
            else None
        )
        or None
    )
    return ExercisePublicResponse(
        id=exercise.id,
        exercise_type=exercise.exercise_type,
        difficulty=exercise.difficulty,
        category=exercise.category.name if exercise.category else "general",
        category_display_name=(
            exercise.category.display_name if exercise.category else "General"
        ),
        audio_url=f"/api/audio/{exercise.id}" if audio_ok else None,
        audio_available=audio_ok,
        duration=af.duration if af else None,
        source_dataset=exercise.source_dataset,
        topic=meta.get("topic"),
        subtopic=meta.get("subtopic"),
        definition=definition,
    )


def list_categories(db: Session) -> list[CategoryResponse]:
    """Return categories along with active exercise counts."""
    stmt = (
        select(
            Category.id,
            Category.name,
            Category.display_name,
            Category.description,
            func.count(Exercise.id).label("exercise_count"),
        )
        .outerjoin(
            Exercise,
            (Exercise.category_id == Category.id) & (Exercise.is_active.is_(True)),
        )
        .group_by(Category.id)
        .order_by(Category.display_name.asc())
    )
    rows = db.execute(stmt).all()
    return [
        CategoryResponse(
            id=row.id,
            name=row.name,
            display_name=row.display_name,
            description=row.description,
            exercise_count=int(row.exercise_count),
        )
        for row in rows
    ]


def _build_exercise_filters(
    exercise_type: str | None,
    difficulty: str | None,
    category: str | None,
    audio_only: bool = False,
):
    conditions = [Exercise.is_active.is_(True)]
    if exercise_type:
        conditions.append(Exercise.exercise_type == exercise_type.lower())
    if difficulty:
        conditions.append(Exercise.difficulty == difficulty.lower())
    if category:
        conditions.append(Category.name == category.lower())
    if audio_only:
        conditions.append(
            Exercise.audio_file.has(AudioFile.generation_status == "generated")
        )
    return conditions


def list_exercises(
    db: Session,
    audio_dir: Path,
    exercise_type: str | None = None,
    difficulty: str | None = None,
    category: str | None = None,
    audio_only: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ExercisePublicResponse], int, int]:
    """Return paginated active exercises without exposing reference_text."""
    conditions = _build_exercise_filters(
        exercise_type, difficulty, category, audio_only=audio_only
    )

    count_stmt = (
        select(func.count(Exercise.id))
        .select_from(Exercise)
        .join(Category, Exercise.category_id == Category.id)
        .where(*conditions)
    )
    total = int(db.scalar(count_stmt) or 0)
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    stmt = (
        select(Exercise)
        .join(Category, Exercise.category_id == Category.id)
        .options(joinedload(Exercise.category), joinedload(Exercise.audio_file))
        .where(*conditions)
        .order_by(
            Exercise.audio_file_id.is_(None).asc(),
            Exercise.created_at.desc(),
            Exercise.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [to_public_exercise(ex, audio_dir) for ex in db.scalars(stmt).all()]
    return items, total, total_pages


def get_random_exercise(
    db: Session,
    audio_dir: Path,
    exercise_type: str | None = None,
    difficulty: str | None = None,
    category: str | None = None,
) -> ExercisePublicResponse:
    """Return a single random active exercise matching optional filters.

    Prefers exercises with generated audio when available.
    """
    conditions = _build_exercise_filters(exercise_type, difficulty, category)
    base_stmt = (
        select(Exercise)
        .join(Category, Exercise.category_id == Category.id)
        .options(joinedload(Exercise.category), joinedload(Exercise.audio_file))
    )
    exercise = db.scalar(
        base_stmt.where(
            *conditions,
            Exercise.audio_file.has(AudioFile.generation_status == "generated"),
        )
        .order_by(func.random())
        .limit(1)
    )
    if exercise is None:
        exercise = db.scalar(
            base_stmt.where(*conditions).order_by(func.random()).limit(1)
        )
    if exercise is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active exercises match the selected filters.",
        )
    return to_public_exercise(exercise, audio_dir)


def get_active_exercise_or_404(db: Session, exercise_id: str) -> Exercise:
    """Fetch an active exercise with category and audio metadata or raise 404."""
    stmt = (
        select(Exercise)
        .options(joinedload(Exercise.category), joinedload(Exercise.audio_file))
        .where(Exercise.id == exercise_id, Exercise.is_active.is_(True))
    )
    exercise = db.scalar(stmt)
    if exercise is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Exercise not found or not active.",
        )
    return exercise

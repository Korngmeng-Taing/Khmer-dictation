"""Dictation submission, history, and dashboard aggregation services."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.category import Category
from app.models.exercise import Exercise
from app.models.exercise_attempt import ExerciseAttempt
from app.schemas.dictation import DictationSubmitResponse
from app.schemas.history import (
    ActivityPoint,
    AttemptHistoryItem,
    CategoryProgress,
    DashboardResponse,
    DifficultyProgress,
    HistoryListResponse,
)
from app.services.exercise_service import get_active_exercise_or_404
from app.services.khmer_evaluator import evaluate_dictation
from app.services.session_service import get_session_or_404


def submit_dictation_attempt(
    db: Session,
    session_id: str,
    exercise_id: str,
    submitted_answer: str,
    client_attempt_id: str | None = None,
) -> DictationSubmitResponse:
    """Validate session & exercise, evaluate Khmer answer, and persist attempt."""
    session = get_session_or_404(db, session_id, touch=False)
    exercise = get_active_exercise_or_404(db, exercise_id)

    if client_attempt_id:
        existing = db.scalar(
            select(ExerciseAttempt)
            .options(joinedload(ExerciseAttempt.exercise).joinedload(Exercise.category))
            .where(
                ExerciseAttempt.session_id == session.session_id,
                ExerciseAttempt.client_attempt_id == client_attempt_id,
            )
        )
        if existing is not None:
            return _to_submit_response(existing)

    evaluation = evaluate_dictation(
        reference_text=exercise.reference_text,
        submitted_answer=submitted_answer,
    )
    stored_details = dict(evaluation["error_details"])
    stored_details.update(
        {
            "reference_text": evaluation["reference_text"],
            "normalized_reference": evaluation["normalized_reference"],
            "normalized_answer": evaluation["normalized_answer"],
            "reference_length": evaluation["reference_length"],
            "substitutions": evaluation["substitutions"],
            "deletions": evaluation["deletions"],
            "insertions": evaluation["insertions"],
        }
    )

    now = datetime.now(timezone.utc)
    attempt = ExerciseAttempt(
        id=str(uuid.uuid4()),
        session_id=session.session_id,
        exercise_id=exercise.id,
        client_attempt_id=client_attempt_id,
        submitted_answer=submitted_answer,
        cer=evaluation["cer"],
        accuracy=evaluation["accuracy"],
        error_details=stored_details,
        submitted_at=now,
    )
    session.last_active_at = now
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if client_attempt_id:
            existing = db.scalar(
                select(ExerciseAttempt)
                .options(joinedload(ExerciseAttempt.exercise).joinedload(Exercise.category))
                .where(
                    ExerciseAttempt.session_id == session.session_id,
                    ExerciseAttempt.client_attempt_id == client_attempt_id,
                )
            )
            if existing is not None:
                return _to_submit_response(existing)
        raise
    db.refresh(attempt)

    return _to_submit_response(attempt)


def _to_submit_response(attempt: ExerciseAttempt) -> DictationSubmitResponse:
    """Convert a persisted attempt into the public submission response."""
    exercise = attempt.exercise
    details = attempt.error_details or {}
    # Surface the stored meaning/translation/definition when the exercise has one.
    meta = exercise.source_metadata or {}
    meaning = (
        meta.get("meaning_km")
        or meta.get("en_translate")
        or meta.get("definition")
        or None
    )

    return DictationSubmitResponse(
        attempt_id=attempt.id,
        session_id=attempt.session_id,
        exercise_id=attempt.exercise_id,
        exercise_type=exercise.exercise_type,
        difficulty=exercise.difficulty,
        category=exercise.category.name if exercise.category else "general",
        reference_text=details.get("reference_text", exercise.reference_text),
        submitted_answer=attempt.submitted_answer,
        normalized_reference=details.get("normalized_reference", exercise.reference_text),
        normalized_answer=details.get("normalized_answer", attempt.submitted_answer),
        reference_length=details.get("reference_length", len(exercise.reference_text)),
        substitutions=details.get("substitutions", 0),
        deletions=details.get("deletions", 0),
        insertions=details.get("insertions", 0),
        cer=attempt.cer,
        accuracy=attempt.accuracy,
        error_details=details,
        meaning=meaning,
        submitted_at=attempt.submitted_at,
    )


def _to_history_item(attempt: ExerciseAttempt) -> AttemptHistoryItem:
    ex = attempt.exercise
    cat = ex.category if ex else None
    return AttemptHistoryItem(
        attempt_id=attempt.id,
        exercise_id=attempt.exercise_id,
        exercise_type=ex.exercise_type if ex else "sentence",
        difficulty=ex.difficulty if ex else "beginner",
        category=cat.name if cat else "general",
        category_display_name=cat.display_name if cat else "General",
        submitted_answer=attempt.submitted_answer,
        reference_text=ex.reference_text if ex else "",
        cer=attempt.cer,
        accuracy=attempt.accuracy,
        submitted_at=attempt.submitted_at,
    )


def get_session_history(
    db: Session,
    session_id: str,
    page: int = 1,
    page_size: int = 20,
) -> HistoryListResponse:
    """Return paginated attempt history for an anonymous session."""
    session = get_session_or_404(db, session_id, touch=False)

    total = int(
        db.scalar(
            select(func.count(ExerciseAttempt.id)).where(
                ExerciseAttempt.session_id == session.session_id
            )
        )
        or 0
    )

    stmt = (
        select(ExerciseAttempt)
        .options(
            joinedload(ExerciseAttempt.exercise).joinedload(Exercise.category)
        )
        .where(ExerciseAttempt.session_id == session.session_id)
        .order_by(desc(ExerciseAttempt.submitted_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    attempts = db.scalars(stmt).all()

    return HistoryListResponse(
        session_id=session.session_id,
        items=[_to_history_item(a) for a in attempts],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_session_dashboard(db: Session, session_id: str) -> DashboardResponse:
    """Compute real database progress statistics for an anonymous session."""
    session = get_session_or_404(db, session_id, touch=False)

    agg_row = db.execute(
        select(
            func.count(ExerciseAttempt.id).label("total_attempts"),
            func.count(func.distinct(ExerciseAttempt.exercise_id)).label(
                "completed_exercises"
            ),
            func.avg(ExerciseAttempt.accuracy).label("average_accuracy"),
            func.max(ExerciseAttempt.accuracy).label("highest_accuracy"),
        ).where(ExerciseAttempt.session_id == session.session_id)
    ).one()

    total_attempts = int(agg_row.total_attempts or 0)
    completed_exercises = int(agg_row.completed_exercises or 0)
    average_accuracy = round(float(agg_row.average_accuracy or 0.0), 2)
    highest_accuracy = round(float(agg_row.highest_accuracy or 0.0), 2)

    diff_rows = db.execute(
        select(
            Exercise.difficulty,
            func.count(ExerciseAttempt.id).label("attempts"),
            func.avg(ExerciseAttempt.accuracy).label("avg_acc"),
        )
        .join(Exercise, ExerciseAttempt.exercise_id == Exercise.id)
        .where(ExerciseAttempt.session_id == session.session_id)
        .group_by(Exercise.difficulty)
    ).all()
    accuracy_by_difficulty = [
        DifficultyProgress(
            difficulty=row.difficulty,
            attempts=int(row.attempts),
            average_accuracy=round(float(row.avg_acc or 0.0), 2),
        )
        for row in diff_rows
    ]

    cat_rows = db.execute(
        select(
            Category.name,
            Category.display_name,
            func.count(ExerciseAttempt.id).label("attempts"),
            func.avg(ExerciseAttempt.accuracy).label("avg_acc"),
        )
        .join(Exercise, ExerciseAttempt.exercise_id == Exercise.id)
        .join(Category, Exercise.category_id == Category.id)
        .where(ExerciseAttempt.session_id == session.session_id)
        .group_by(Category.name, Category.display_name)
        .order_by(desc("attempts"))
    ).all()
    accuracy_by_category = [
        CategoryProgress(
            category=row.name,
            display_name=row.display_name,
            attempts=int(row.attempts),
            average_accuracy=round(float(row.avg_acc or 0.0), 2),
        )
        for row in cat_rows
    ]

    recent_stmt = (
        select(ExerciseAttempt)
        .options(
            joinedload(ExerciseAttempt.exercise).joinedload(Exercise.category)
        )
        .where(ExerciseAttempt.session_id == session.session_id)
        .order_by(desc(ExerciseAttempt.submitted_at))
        .limit(10)
    )
    recent_attempts = [_to_history_item(a) for a in db.scalars(recent_stmt).all()]

    # Take the 30 most recent attempts, then render them oldest-first so the
    # progress chart shows the latest activity instead of freezing at #30.
    activity_stmt = (
        select(ExerciseAttempt)
        .options(
            joinedload(ExerciseAttempt.exercise).joinedload(Exercise.category)
        )
        .where(ExerciseAttempt.session_id == session.session_id)
        .order_by(desc(ExerciseAttempt.submitted_at))
        .limit(30)
    )
    activity_attempts = list(reversed(db.scalars(activity_stmt).all()))
    activity_over_time = [
        ActivityPoint(
            attempt_id=a.id,
            submitted_at=a.submitted_at,
            accuracy=a.accuracy,
            cer=a.cer,
            difficulty=a.exercise.difficulty if a.exercise else "beginner",
            category=(
                a.exercise.category.name
                if a.exercise and a.exercise.category
                else "general"
            ),
        )
        for a in activity_attempts
    ]

    return DashboardResponse(
        session_id=session.session_id,
        total_attempts=total_attempts,
        completed_exercises=completed_exercises,
        average_accuracy=average_accuracy,
        highest_accuracy=highest_accuracy,
        accuracy_by_difficulty=accuracy_by_difficulty,
        accuracy_by_category=accuracy_by_category,
        recent_attempts=recent_attempts,
        activity_over_time=activity_over_time,
    )

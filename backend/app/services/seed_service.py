"""Idempotent importer for processed KhmerDictation exercises and audio manifests."""

from __future__ import annotations

import json
import logging
import uuid
import wave
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models.audio_file import AudioFile
from app.models.category import Category
from app.models.exercise import Exercise

logger = logging.getLogger(__name__)


def _display_name_from_slug(slug: str) -> str:
    return " ".join(part.capitalize() for part in slug.split("-") if part) or "General"


def _load_audio_manifest(manifest_path: Path | None) -> dict[str, dict[str, Any]]:
    if not manifest_path or not manifest_path.exists():
        return {}
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = raw.get("items", []) if isinstance(raw, dict) else raw
    return {item["exercise_id"]: item for item in items if "exercise_id" in item}


def _discover_disk_audio(audio_dir: Path | None) -> dict[str, dict[str, Any]]:
    """Scan audio_dir for valid .wav files so partial manifest updates preserve them."""
    if not audio_dir or not audio_dir.exists():
        return {}
    discovered: dict[str, dict[str, Any]] = {}
    for wav_path in audio_dir.glob("*.wav"):
        if wav_path.stat().st_size <= 44:
            continue
        try:
            with wave.open(str(wav_path), "rb") as wf:
                sr = wf.getframerate()
                frames = wf.getnframes()
                duration = round(frames / sr, 3) if sr > 0 else 0.0
        except wave.Error:
            continue
        ex_id = wav_path.stem
        discovered[ex_id] = {
            "exercise_id": ex_id,
            "file_path": f"audio/generated/{wav_path.name}",
            "file_format": "wav",
            "duration": duration,
            "sample_rate": sr,
            "generation_status": "generated",
        }
    return discovered


def import_exercises_to_db(
    db: Session,
    exercises_json_path: Path,
    manifest_json_path: Path | None = None,
    audio_dir: Path | None = None,
    activate_approved: bool = True,
    activate_all: bool = False,
    deactivate_missing: bool = True,
) -> dict[str, int]:
    """Import curated exercises and audio metadata idempotently into PostgreSQL."""
    exercises_data = json.loads(exercises_json_path.read_text(encoding="utf-8"))
    resolved_audio_dir = audio_dir or (
        manifest_json_path.parent if manifest_json_path else None
    )
    audio_map = _discover_disk_audio(resolved_audio_dir)
    audio_map.update(_load_audio_manifest(manifest_json_path))
    has_audio_source = bool(
        (manifest_json_path and manifest_json_path.exists())
        or (resolved_audio_dir and resolved_audio_dir.exists())
    )

    existing_categories = {
        cat.name: cat for cat in db.scalars(select(Category)).all()
    }
    stats = {"categories_created": 0, "exercises_upserted": 0, "audio_upserted": 0}
    imported_ids: set[str] = set()

    for item in exercises_data:
        imported_ids.add(str(item["exercise_id"]))
        cat_slug = str(item.get("category") or "general").strip().lower()
        category = existing_categories.get(cat_slug)
        if category is None:
            meta_topic = (item.get("metadata") or {}).get("topic")
            display = (
                str(meta_topic).strip()
                if meta_topic
                else _display_name_from_slug(cat_slug)
            )
            category = Category(
                name=cat_slug,
                display_name=display,
                description=f"Khmer dictation exercises in {display}",
            )
            db.add(category)
            db.flush()
            existing_categories[cat_slug] = category
            stats["categories_created"] += 1

        ex_id = str(item["exercise_id"])
        review_status = str(item.get("review_status") or "pending_review")
        is_active = activate_all or (activate_approved and review_status == "approved")

        source_meta = dict(item.get("metadata") or {})
        if item.get("source_license"):
            source_meta["license"] = item["source_license"]
        if item.get("source_attribution"):
            source_meta["attribution"] = item["source_attribution"]

        exercise = db.get(Exercise, ex_id)
        if exercise is None:
            exercise = Exercise(
                id=ex_id,
                exercise_type=str(item["exercise_type"]),
                reference_text=str(item["reference_text"]),
                difficulty=str(item["difficulty"]),
                category_id=category.id,
                source_dataset=str(item["source_dataset"]),
                source_record_id=str(item["source_record_id"]),
                source_metadata=source_meta,
                review_status=review_status,
                is_active=is_active,
            )
            db.add(exercise)
            db.flush()
        else:
            exercise.exercise_type = str(item["exercise_type"])
            exercise.reference_text = str(item["reference_text"])
            exercise.difficulty = str(item["difficulty"])
            exercise.category_id = category.id
            exercise.source_metadata = source_meta
            exercise.review_status = review_status
            if activate_all or activate_approved:
                exercise.is_active = is_active
        stats["exercises_upserted"] += 1

        audio_info = audio_map.get(ex_id)
        if audio_info and audio_info.get("generation_status") == "generated":
            audio_rec = db.scalar(
                select(AudioFile).where(AudioFile.exercise_id == ex_id)
            )
            if audio_rec is None:
                audio_rec = AudioFile(
                    id=str(uuid.uuid4()),
                    exercise_id=ex_id,
                    file_path=str(audio_info["file_path"]),
                    file_format=str(audio_info.get("file_format") or "wav"),
                    duration=float(audio_info.get("duration") or 0.0),
                    sample_rate=int(audio_info.get("sample_rate") or 44100),
                    generation_status="generated",
                )
                db.add(audio_rec)
                db.flush()
            else:
                audio_rec.file_path = str(audio_info["file_path"])
                audio_rec.duration = float(audio_info.get("duration") or 0.0)
                audio_rec.sample_rate = int(audio_info.get("sample_rate") or 44100)
                audio_rec.generation_status = "generated"
            exercise.audio_file_id = audio_rec.id
            stats["audio_upserted"] += 1
        elif has_audio_source:
            if exercise.audio_file_id is not None:
                exercise.audio_file_id = None
                db.flush()
            db.execute(delete(AudioFile).where(AudioFile.exercise_id == ex_id))

    if deactivate_missing and imported_ids:
        db.execute(
            update(Exercise)
            .where(Exercise.id.not_in(imported_ids), Exercise.is_active.is_(True))
            .values(is_active=False)
        )

    db.commit()
    logger.info("Import summary: %s", stats)
    return stats

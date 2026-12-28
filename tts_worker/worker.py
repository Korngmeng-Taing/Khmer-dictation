"""Redis-driven multi-model TTS worker (VoxCPM2 + local MMS VITS) storing audio in MinIO."""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import soundfile as sf
from minio import Minio
from redis import Redis
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.audio_file import AudioFile
from app.models.exercise import Exercise
from app.models.tts_job import TTSJob
from scripts.tts_pipeline.synthesizer import MmsVitsBackend, VoxCPM2Backend, synthesize_text
from scripts.tts_pipeline.validator import validate_audio_file

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("tts-worker")

TTS_QUEUE = "khmerdictation:tts"
TTS_PROCESSING = "khmerdictation:tts:processing"
TTS_ATTEMPTS = "khmerdictation:tts:attempts"
MAX_JOB_ATTEMPTS = 3


def resolve_lora_weights() -> str | None:
    """Use an explicitly configured adapter or the standard mounted Colab path."""
    configured = os.getenv("TTS_LORA_WEIGHTS", "").strip()
    if configured:
        path = Path(configured)
        if not path.exists():
            raise FileNotFoundError(f"Configured TTS_LORA_WEIGHTS does not exist: {path}")
        return str(path)

    default_path = Path("/app/models/khmer_lora/latest")
    if default_path.exists():
        logger.info("Using Colab LoRA adapter at %s", default_path)
        return str(default_path)

    logger.info("No LoRA adapter found; using the base VoxCPM2 model")
    return None


def _safe_model_slug(model_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", model_id).strip("_") or "default"


def _is_mms_model_dir(path: Path) -> bool:
    config_file = path / "config.json"
    if not path.is_dir() or not config_file.is_file():
        return False
    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))
    except Exception:
        return False
    archs = data.get("architectures") or []
    return data.get("model_type") == "vits" or "VitsModel" in archs


class BackendManager:
    """Lazily load and cache TTS backends keyed by requested model_id."""

    def __init__(self) -> None:
        self.default_model_id = os.getenv("TTS_MODEL_ID", "openbmb/VoxCPM2").strip() or "openbmb/VoxCPM2"
        self.models_dir = Path(os.getenv("MODELS_DIR", "/app/models"))
        self._cache: dict[str, VoxCPM2Backend | MmsVitsBackend] = {}

    def get(self, requested_model: str | None) -> VoxCPM2Backend | MmsVitsBackend:
        model_id = (requested_model or "").strip()
        if not model_id or model_id == "pending":
            model_id = self.default_model_id

        if model_id in self._cache:
            return self._cache[model_id]

        mms_dir = self.models_dir / model_id
        if _is_mms_model_dir(mms_dir):
            # Local fine-tuned MMS folders carry their own tuned config.json values.
            backend: VoxCPM2Backend | MmsVitsBackend = MmsVitsBackend(
                model_id=model_id,
                model_path=mms_dir,
                device=os.getenv("TTS_DEVICE", "auto"),
            )
            self._cache[model_id] = backend
            return backend

        if model_id == self.default_model_id or model_id.startswith("openbmb/VoxCPM2"):
            lora_weights = resolve_lora_weights()
            backend = VoxCPM2Backend(
                model_id=self.default_model_id,
                device=os.getenv("TTS_DEVICE", "auto"),
                voice_source=os.getenv("TTS_VOICE_SOURCE", "woman-2"),
                inference_timesteps=int(os.getenv("TTS_INFERENCE_STEPS", "12")),
                lora_weights_path=lora_weights,
            )
            self._cache[model_id] = backend
            return backend

        raise ValueError(f"Unknown or missing TTS model: {model_id}")


def minio_client() -> Minio:
    return Minio(
        os.environ["MINIO_ENDPOINT"],
        access_key=os.environ["MINIO_ACCESS_KEY"],
        secret_key=os.environ["MINIO_SECRET_KEY"],
        secure=os.getenv("MINIO_SECURE", "false").lower() == "true",
    )


def recover_processing_jobs(queue: Redis) -> None:
    """Return jobs left in the processing list by a crashed worker to the queue."""
    recovered = 0
    while True:
        job_id = queue.rpoplpush(TTS_PROCESSING, TTS_QUEUE)
        if not job_id:
            break
        recovered += 1
    if recovered:
        logger.warning("Recovered %d interrupted TTS job(s) from the processing list", recovered)


def mark_job_failed(job_id: str, message: str) -> None:
    """Persist a terminal failure for a job that raised outside normal handling."""
    try:
        with SessionLocal() as db:
            job = db.scalar(select(TTSJob).where(TTSJob.id == job_id))
            if job is None or job.status in {"completed", "failed"}:
                return
            job.status = "failed"
            job.error_message = message[:2000]
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
    except Exception:
        logger.exception("Could not mark TTS job %s as failed", job_id)


def process_job(job_id: str, backends: BackendManager) -> None:
    settings_bucket = os.getenv("MINIO_AUDIO_BUCKET", "khmer-audio")
    client = minio_client()
    if not client.bucket_exists(settings_bucket):
        client.make_bucket(settings_bucket)

    with SessionLocal() as db:
        job = db.scalar(select(TTSJob).where(TTSJob.id == job_id))
        if not job:
            logger.warning("Unknown TTS job %s", job_id)
            return
        if job.status in {"completed", "failed"}:
            logger.info("Skipping TTS job %s already in terminal state %s", job_id, job.status)
            return
        exercise = db.scalar(select(Exercise).where(Exercise.id == job.exercise_id))
        if not exercise:
            job.status = "failed"
            job.error_message = "Exercise not found"
            db.commit()
            return
        job.status = "generating"
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        try:
            backend = backends.get(job.model_version)
            # Record what the worker actually loaded instead of the schema default.
            model_id = str(getattr(backend, "model_id", "openbmb/VoxCPM2"))
            model_label = model_id
            if getattr(backend, "lora_weights_path", None):
                model_label += " + LoRA"
            job.model_version = model_label[:200]
            job.voice_id = str(getattr(backend, "voice_source", "unknown"))[:100]
            db.commit()

            waveform, sample_rate = synthesize_text(
                backend,
                exercise.reference_text,
                exercise_type=exercise.exercise_type,
                repeat_vocab=os.getenv("TTS_REPEAT_VOCAB", "true").lower() in {"1", "true", "yes", "on"},
            )
            wav = np.asarray(waveform, dtype=np.float32)
            if wav.size == 0 or not np.isfinite(wav).all():
                raise RuntimeError("Synthesized waveform is empty or contains NaN/Inf")
            with tempfile.TemporaryDirectory() as temp_dir:
                wav_path = Path(temp_dir) / f"{exercise.id}.wav"
                sf.write(str(wav_path), wav, sample_rate, subtype="PCM_16")
                validation = validate_audio_file(wav_path, exercise.id)
                if not validation.is_valid:
                    raise RuntimeError("Audio validation failed: " + ", ".join(validation.issues))
                logger.info(
                    "Validated %s: %.3fs @ %d Hz, RMS=%.6f, peak=%.6f",
                    exercise.id,
                    validation.duration,
                    validation.sample_rate,
                    validation.rms_energy,
                    validation.peak_amplitude,
                )
                is_default_model = model_id == backends.default_model_id
                object_name = (
                    f"generated/{exercise.id}.wav"
                    if is_default_model
                    else f"generated/{exercise.id}/{_safe_model_slug(model_id)}.wav"
                )
                client.fput_object(settings_bucket, object_name, str(wav_path), content_type="audio/wav")
                stored = client.stat_object(settings_bucket, object_name)
                if int(stored.size) != wav_path.stat().st_size:
                    raise RuntimeError(
                        f"Uploaded object size mismatch: stored={stored.size}, local={wav_path.stat().st_size}"
                    )
                audio = db.scalar(
                    select(AudioFile).where(
                        AudioFile.exercise_id == exercise.id,
                        AudioFile.model_version == model_id,
                    )
                )
                if audio is None:
                    audio_id = (
                        f"audio_{exercise.id}"
                        if is_default_model
                        else f"audio_{exercise.id}_{_safe_model_slug(model_id)}"
                    )[:64]
                    audio = AudioFile(
                        id=audio_id,
                        exercise_id=exercise.id,
                        model_version=model_id,
                        file_path=f"s3://{settings_bucket}/{object_name}",
                        file_format="wav",
                        duration=validation.duration,
                        sample_rate=validation.sample_rate,
                        generation_status="generated",
                    )
                    db.add(audio)
                    db.flush()
                else:
                    audio.file_path = f"s3://{settings_bucket}/{object_name}"
                    audio.duration = validation.duration
                    audio.sample_rate = validation.sample_rate
                    audio.generation_status = "generated"
                if exercise.audio_file_id is None or is_default_model:
                    exercise.audio_file_id = audio.id
                if is_default_model or exercise.review_status != "approved":
                    exercise.review_status = "needs_review"
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
        except Exception as exc:
            logger.exception("TTS job %s failed", job_id)
            job.status = "failed"
            job.error_message = str(exc)[:2000]
            if exercise.review_status != "approved":
                exercise.review_status = (
                    "needs_review"
                    if exercise.audio_file
                    and exercise.audio_file.generation_status == "generated"
                    else "draft"
                )
            db.commit()


def main() -> None:
    queue = Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    import torch

    cpu_threads = int(os.getenv("TTS_CPU_THREADS", "0"))
    if cpu_threads > 0:
        torch.set_num_threads(cpu_threads)
        torch.set_num_interop_threads(max(1, min(4, cpu_threads // 2)))
    backends = BackendManager()
    recover_processing_jobs(queue)
    logger.info("TTS worker ready (default model: %s)", backends.default_model_id)
    while True:
        # Move the job to a processing list atomically. A crash leaves it there
        # instead of losing it, and the next worker startup requeues it.
        job_id = queue.blmove(
            TTS_QUEUE, TTS_PROCESSING, timeout=0, src="LEFT", dest="RIGHT"
        )
        try:
            process_job(job_id, backends)
        except Exception as exc:
            logger.exception("Unhandled error processing TTS job %s", job_id)
            attempts = int(queue.hincrby(TTS_ATTEMPTS, job_id, 1))
            if attempts < MAX_JOB_ATTEMPTS:
                queue.lpush(TTS_QUEUE, job_id)
                logger.warning(
                    "Requeued TTS job %s after error (attempt %d/%d)",
                    job_id,
                    attempts,
                    MAX_JOB_ATTEMPTS,
                )
            else:
                mark_job_failed(
                    job_id,
                    f"TTS worker failed after {attempts} attempts: {exc}",
                )
                queue.hdel(TTS_ATTEMPTS, job_id)
        else:
            queue.hdel(TTS_ATTEMPTS, job_id)
        finally:
            queue.lrem(TTS_PROCESSING, 1, job_id)


if __name__ == "__main__":
    main()

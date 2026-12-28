"""Tests for multi-model TTS discovery and per-model audio streaming."""

from __future__ import annotations

import json
import wave
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.audio_file import AudioFile
from app.models.category import Category
from app.models.exercise import Exercise
from app.services.tts_models import discover_tts_models


def _write_wav(path: Path, sample_rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x01" * 1600)


def test_discover_tts_models_finds_mms_vits_dirs(tmp_path: Path) -> None:
    mms_dir = tmp_path / "mms-khm-6753"
    mms_dir.mkdir()
    (mms_dir / "config.json").write_text(
        json.dumps({"model_type": "vits", "architectures": ["VitsModel"]}),
        encoding="utf-8",
    )
    non_mms = tmp_path / "khmer_lora"
    non_mms.mkdir()

    models = discover_tts_models(tmp_path, default_model_id="openbmb/VoxCPM2")
    assert [m.id for m in models] == [
        "openbmb/VoxCPM2",
        "mms-khm-6753",
    ]
    assert models[0].is_default is True
    assert models[1].backend == "mms"
    assert models[1].is_default is False


def test_tts_models_endpoint_and_variant_streaming(tmp_path: Path) -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    audio_dir = tmp_path / "audio" / "generated"
    models_dir = tmp_path / "models"
    mms_dir = models_dir / "mms-khm-6753"
    mms_dir.mkdir(parents=True)
    (mms_dir / "config.json").write_text(
        json.dumps({"model_type": "vits", "architectures": ["VitsModel"]}),
        encoding="utf-8",
    )

    default_wav = audio_dir / "ex_multi.wav"
    mms_wav = audio_dir / "ex_multi_mms-khm-6753.wav"
    _write_wav(default_wav, 44100)
    _write_wav(mms_wav, 16000)

    with TestingSessionLocal() as db:
        cat = Category(name="general", display_name="General")
        db.add(cat)
        db.flush()

        ex = Exercise(
            id="ex_multi",
            exercise_type="vocabulary",
            reference_text="សួស្តី",
            difficulty="beginner",
            category_id=cat.id,
            source_dataset="test",
            source_record_id="multi_1",
            source_metadata={},
            review_status="approved",
            is_active=True,
        )
        db.add(ex)
        db.flush()

        af_default = AudioFile(
            id="audio_ex_multi",
            exercise_id=ex.id,
            model_version="openbmb/VoxCPM2",
            file_path=str(default_wav),
            file_format="wav",
            duration=0.1,
            sample_rate=44100,
            generation_status="generated",
        )
        af_mms = AudioFile(
            id="audio_ex_multi_mms",
            exercise_id=ex.id,
            model_version="mms-khm-6753",
            file_path=str(mms_wav),
            file_format="wav",
            duration=0.1,
            sample_rate=16000,
            generation_status="generated",
        )
        db.add_all([af_default, af_mms])
        db.flush()
        ex.audio_file_id = af_default.id
        db.commit()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings() -> Settings:
        return Settings(
            AUDIO_DIR=str(audio_dir),
            MODELS_DIR=str(models_dir),
            ADMIN_API_KEY="test-admin-key",
        )

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    with TestClient(app) as client:
        models_res = client.get("/api/tts-models")
        assert models_res.status_code == 200
        assert [m["id"] for m in models_res.json()] == [
            "openbmb/VoxCPM2",
            "mms-khm-6753",
        ]

        ex_res = client.get("/api/exercises/ex_multi")
        assert ex_res.status_code == 200
        variants = ex_res.json()["available_models"]
        assert {v["model_id"] for v in variants} == {
            "openbmb/VoxCPM2",
            "mms-khm-6753",
        }

        default_audio = client.get("/api/audio/ex_multi")
        assert default_audio.status_code == 200
        assert default_audio.headers["content-type"] == "audio/wav"

        mms_audio = client.get("/api/audio/ex_multi?model=mms-khm-6753")
        assert mms_audio.status_code == 200
        assert mms_audio.headers["content-type"] == "audio/wav"

        missing_audio = client.get("/api/audio/ex_multi?model=nonexistent")
        assert missing_audio.status_code == 404

        admin_headers = {"Authorization": "Bearer test-admin-key"}
        admin_list = client.get("/api/admin/exercises", headers=admin_headers)
        assert admin_list.status_code == 200
        assert set(admin_list.json()[0]["available_models"]) == {
            "openbmb/VoxCPM2",
            "mms-khm-6753",
        }

        admin_mms_audio = client.get(
            "/api/admin/exercises/ex_multi/audio?model=mms-khm-6753",
            headers=admin_headers,
        )
        assert admin_mms_audio.status_code == 200
        assert admin_mms_audio.headers["content-type"] == "audio/wav"

        admin_mms_diag = client.get(
            "/api/admin/exercises/ex_multi/audio/diagnostics?model=mms-khm-6753",
            headers=admin_headers,
        )
        assert admin_mms_diag.status_code == 200
        assert admin_mms_diag.json()["model_name"] == "mms-khm-6753"
        assert admin_mms_diag.json()["sample_rate"] == 16000

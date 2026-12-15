"""Integration tests for sessions, exercises, audio streaming, dictation, and dashboard."""

import json
import struct
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.services.seed_service import import_exercises_to_db


def _write_test_wav(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(44100)
        frames = b"".join(struct.pack("<h", 1000 if i % 2 == 0 else -1000) for i in range(22050))
        wf.writeframes(frames)


@pytest.fixture()
def api_env(tmp_path: Path):
    """Set up isolated SQLite DB, audio dir, seeded exercises, and TestClient."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    audio_dir = tmp_path / "audio" / "generated"
    _write_test_wav(audio_dir / "ex_beg_1.wav")

    exercises_json = tmp_path / "exercises.json"
    exercises_json.write_text(
        json.dumps(
            [
                {
                    "exercise_id": "ex_beg_1",
                    "exercise_type": "sentence",
                    "reference_text": "សួស្តីបងប្អូន។",
                    "difficulty": "beginner",
                    "category": "greetings",
                    "source_dataset": "ddd",
                    "source_record_id": "g_1",
                    "review_status": "approved",
                    "metadata": {"topic": "Greetings", "en_translate": "Hello everyone."},
                },
                {
                    "exercise_id": "ex_int_1",
                    "exercise_type": "sentence",
                    "reference_text": "កាំភ្លើង",
                    "difficulty": "intermediate",
                    "category": "recipes",
                    "source_dataset": "ddd",
                    "source_record_id": "r_1",
                    "review_status": "approved",
                    "metadata": {"topic": "Recipes"},
                },
                {
                    "exercise_id": "ex_inactive",
                    "exercise_type": "sentence",
                    "reference_text": "មិនសកម្ម",
                    "difficulty": "advanced",
                    "category": "recipes",
                    "source_dataset": "ddd",
                    "source_record_id": "r_2",
                    "review_status": "pending_review",
                    "metadata": {"topic": "Recipes"},
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    manifest_json = audio_dir / "manifest.json"
    manifest_json.write_text(
        json.dumps(
            {
                "items": [
                    {
                        "exercise_id": "ex_beg_1",
                        "file_path": "audio/generated/ex_beg_1.wav",
                        "file_format": "wav",
                        "duration": 0.1,
                        "sample_rate": 44100,
                        "generation_status": "generated",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    with TestingSessionLocal() as db:
        first_stats = import_exercises_to_db(db, exercises_json, manifest_json)
        second_stats = import_exercises_to_db(db, exercises_json, manifest_json)
        assert first_stats["exercises_upserted"] == 3
        assert second_stats["categories_created"] == 0

        # Simulate a partial manifest update that omits ex_beg_1 even though its .wav exists on disk
        partial_manifest = tmp_path / "partial_manifest.json"
        partial_manifest.write_text(json.dumps({"items": []}), encoding="utf-8")
        preserve_stats = import_exercises_to_db(
            db, exercises_json, partial_manifest, audio_dir=audio_dir
        )
        assert preserve_stats["audio_upserted"] == 1

    app = create_app()
    app.state.testing_session_local = TestingSessionLocal
    app.state.testing_audio_dir = audio_dir
    test_settings = Settings(
        _env_file=None,
        AUDIO_DIR=str(audio_dir),
        ADMIN_API_KEY="test-admin-key",
    )

    def override_get_db():
        with TestingSessionLocal() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_anonymous_session_lifecycle(api_env: TestClient) -> None:
    created = api_env.post("/api/sessions")
    assert created.status_code == 201
    session_data = created.json()
    sid = session_data["session_id"]
    assert session_data["is_authenticated"] is False

    fetched = api_env.get(f"/api/sessions/{sid}")
    assert fetched.status_code == 200
    assert fetched.json()["session_id"] == sid

    assert api_env.get("/api/sessions/not-a-uuid").status_code == 400
    assert api_env.get("/api/sessions/00000000-0000-4000-8000-000000000000").status_code == 404


def test_exercises_hide_reference_text_and_support_filters(api_env: TestClient) -> None:
    cats = api_env.get("/api/categories")
    assert cats.status_code == 200
    assert len(cats.json()) == 2

    listing = api_env.get("/api/exercises", params={"difficulty": "beginner"})
    assert listing.status_code == 200
    payload = listing.json()
    assert payload["total"] == 1
    item = payload["items"][0]
    assert item["id"] == "ex_beg_1"
    assert "reference_text" not in item
    assert item["audio_available"] is True
    assert item["audio_url"] == "/api/audio/ex_beg_1"

    rnd = api_env.get("/api/exercises/random", params={"category": "greetings"})
    assert rnd.status_code == 200
    assert rnd.json()["id"] == "ex_beg_1"
    assert "reference_text" not in rnd.json()

    single = api_env.get("/api/exercises/ex_int_1")
    assert single.status_code == 200
    assert single.json()["audio_available"] is False
    assert single.json()["definition"] is None
    assert "reference_text" not in single.json()

    # audio_only=True filters out exercises without generated audio
    audio_only_list = api_env.get("/api/exercises", params={"audio_only": "true"})
    assert audio_only_list.status_code == 200
    assert audio_only_list.json()["total"] == 1
    assert audio_only_list.json()["items"][0]["id"] == "ex_beg_1"

    # Inactive pending_review exercise is not served
    assert api_env.get("/api/exercises/ex_inactive").status_code == 404


def test_audio_streaming_and_missing_audio(api_env: TestClient) -> None:
    audio_ok = api_env.get("/api/audio/ex_beg_1")
    assert audio_ok.status_code == 200
    assert audio_ok.headers["content-type"].startswith("audio/wav")
    assert audio_ok.content[:4] == b"RIFF"

    audio_missing = api_env.get("/api/audio/ex_int_1")
    assert audio_missing.status_code == 404


def test_dictation_submission_history_and_dashboard(api_env: TestClient) -> None:
    sid = api_env.post("/api/sessions").json()["session_id"]

    # Empty dashboard initially (no fake stats)
    empty_dash = api_env.get(f"/api/sessions/{sid}/dashboard").json()
    assert empty_dash["total_attempts"] == 0
    assert empty_dash["average_accuracy"] == 0.0

    # Exact answer
    sub1 = api_env.post(
        "/api/dictation/submit",
        json={
            "session_id": sid,
            "exercise_id": "ex_beg_1",
            "submitted_answer": "សួស្តីបងប្អូន។",
        },
    )
    assert sub1.status_code == 201
    r1 = sub1.json()
    assert r1["accuracy"] == 100.0
    assert r1["cer"] == 0.0
    assert r1["reference_text"] == "សួស្តីបងប្អូន។"
    assert r1["meaning"] == "Hello everyone."

    # Empty answer on ex_int_1
    sub2 = api_env.post(
        "/api/dictation/submit",
        json={
            "session_id": sid,
            "exercise_id": "ex_int_1",
            "submitted_answer": "",
        },
    )
    assert sub2.status_code == 201
    assert sub2.json()["accuracy"] == 0.0
    assert sub2.json()["cer"] == 100.0

    # Partial answer on ex_int_1 (missing ំ or extra)
    sub3 = api_env.post(
        "/api/dictation/submit",
        json={
            "session_id": sid,
            "exercise_id": "ex_int_1",
            "submitted_answer": "កាភ្លើង",
        },
    )
    assert sub3.status_code == 201
    assert 0.0 < sub3.json()["accuracy"] < 100.0

    # Invalid exercise ID
    bad_ex = api_env.post(
        "/api/dictation/submit",
        json={"session_id": sid, "exercise_id": "nonexistent", "submitted_answer": "ក"},
    )
    assert bad_ex.status_code == 404

    # History & Dashboard reflect real attempts
    history = api_env.get(f"/api/sessions/{sid}/history").json()
    assert history["total"] == 3
    assert len(history["items"]) == 3

    dash = api_env.get(f"/api/sessions/{sid}/dashboard").json()
    assert dash["total_attempts"] == 3
    assert dash["completed_exercises"] == 2
    assert dash["highest_accuracy"] == 100.0
    assert len(dash["accuracy_by_difficulty"]) == 2
    assert len(dash["accuracy_by_category"]) == 2
    assert len(dash["activity_over_time"]) == 3


def test_vocabulary_exposes_definition_hint_without_reference_text(tmp_path: Path) -> None:
    from app.models.category import Category
    from app.models.exercise import Exercise
    from app.services.exercise_service import to_public_exercise

    ex = Exercise(
        id="ex_vocab_hint",
        exercise_type="vocabulary",
        reference_text="ទឹក",
        difficulty="beginner",
        category_id=1,
        source_dataset="custom_curated_csv",
        source_record_id="csv_row_2",
        source_metadata={"definition": "water"},
        review_status="approved",
        is_active=True,
    )
    ex.category = Category(id=1, name="vocabulary", display_name="Vocabulary")

    dto = to_public_exercise(ex, audio_dir=tmp_path)
    dumped = dto.model_dump()
    assert dumped["definition"] == "water"
    assert "reference_text" not in dumped

    sent = Exercise(
        id="ex_sent_hint",
        exercise_type="sentence",
        reference_text="ខ្ញុំទៅសាលារៀន។",
        difficulty="beginner",
        category_id=2,
        source_dataset="custom_curated_csv",
        source_record_id="csv_row_33",
        source_metadata={
            "en_translate": "I go to school.",
            "hint": "3 words: ខ___  ទ___  ស___ ។",
        },
        review_status="approved",
        is_active=True,
    )
    sent.category = Category(id=2, name="sentences", display_name="Sentences")
    sent_dumped = to_public_exercise(sent, audio_dir=tmp_path).model_dump()
    assert sent_dumped["definition"] == "3 words: ខ___  ទ___  ស___ ។"
    assert "reference_text" not in sent_dumped


def test_handwriting_recognition_endpoint_and_validation(
    api_env: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import base64
    import io
    from PIL import Image, ImageDraw

    bad = api_env.post(
        "/api/dictation/recognize-handwriting",
        json={"image_base64": "not-valid-base64!!!", "multi_line": False},
    )
    assert bad.status_code == 400

    # Pure blank white canvas returns empty text without needing model weights
    blank_buf = io.BytesIO()
    Image.new("RGBA", (120, 60), (255, 255, 255, 255)).save(blank_buf, format="PNG")
    blank_b64 = "data:image/png;base64," + base64.b64encode(blank_buf.getvalue()).decode()
    blank_res = api_env.post(
        "/api/dictation/recognize-handwriting",
        json={"image_base64": blank_b64, "multi_line": False},
    )
    assert blank_res.status_code == 200
    assert blank_res.json()["text"] == ""
    assert blank_res.json()["line_count"] == 0

    class FakeOCR:
        def read(self, image, use_lm=False):
            assert use_lm is False
            assert image.width < 300
            return "ទឹក"

        def read_page(self, image, use_lm=False):
            assert use_lm is False
            return [
                {"box": (0, 0, 120, 40), "text": "ថ្ងៃនេះអាកាសធាតុ"},
                {"box": (0, 60, 80, 100), "text": "ល្អណាស់។"},
            ]

    monkeypatch.setattr(
        "app.services.handwriting_ocr_service.get_khmer_ocr", lambda: FakeOCR()
    )

    ink_img = Image.new("RGBA", (320, 120), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ink_img)
    draw.line([(40, 50), (90, 50), (90, 80)], fill=(17, 24, 39, 255), width=6)
    ink_buf = io.BytesIO()
    ink_img.save(ink_buf, format="PNG")
    ink_b64 = "data:image/png;base64," + base64.b64encode(ink_buf.getvalue()).decode()

    word_res = api_env.post(
        "/api/dictation/recognize-handwriting",
        json={"image_base64": ink_b64, "multi_line": False},
    )
    assert word_res.status_code == 200
    assert word_res.json()["text"] == "ទឹក"
    assert word_res.json()["line_count"] == 1
    assert word_res.json()["lines"] == ["ទឹក"]

    sent_res = api_env.post(
        "/api/dictation/recognize-handwriting",
        json={"image_base64": ink_b64, "multi_line": True},
    )
    assert sent_res.status_code == 200
    assert sent_res.json()["text"] == "ថ្ងៃនេះអាកាសធាតុល្អណាស់។"
    assert sent_res.json()["line_count"] == 2
    assert sent_res.json()["lines"] == ["ថ្ងៃនេះអាកាសធាតុ", "ល្អណាស់។"]

    # Explicit pre-split row images (from stroke-separated frontend rows)
    class RowFakeOCR:
        def __init__(self) -> None:
            self.calls = 0

        def read(self, image, use_lm=False):
            assert use_lm is False
            self.calls += 1
            return "ថ្ងៃនេះ" if self.calls == 1 else "ល្អណាស់។"

    monkeypatch.setattr(
        "app.services.handwriting_ocr_service.get_khmer_ocr", lambda: RowFakeOCR()
    )
    rows_res = api_env.post(
        "/api/dictation/recognize-handwriting",
        json={"line_images_base64": [ink_b64, ink_b64], "multi_line": True},
    )
    assert rows_res.status_code == 200
    assert rows_res.json()["text"] == "ថ្ងៃនេះល្អណាស់។"
    assert rows_res.json()["line_count"] == 2
    assert rows_res.json()["lines"] == ["ថ្ងៃនេះ", "ល្អណាស់។"]

    # Explicit space join mode preserves inter-line separation (phrase per row)
    space_res = api_env.post(
        "/api/dictation/recognize-handwriting",
        json={
            "line_images_base64": [ink_b64, ink_b64],
            "multi_line": True,
            "join_mode": "space",
        },
    )
    assert space_res.status_code == 200
    assert space_res.json()["text"] == "ថ្ងៃនេះ ល្អណាស់។"

    # Thin high-res crop normalization adds stroke stability before ocr.read
    from app.services.handwriting_ocr_service import _prepare_crop_for_ocr

    thin_tall = Image.new("RGB", (260, 140), "white")
    ImageDraw.Draw(thin_tall).line([(30, 70), (220, 70)], fill="#111827", width=2)
    prepped = _prepare_crop_for_ocr(thin_tall)
    # MinFilter(3) dilates 2px line (y=70..71) by 1px onto y=69
    assert prepped.getpixel((100, 69))[0] < 255

ADMIN_HEADERS = {"Authorization": "Bearer test-admin-key"}


def test_admin_audio_preview_requires_auth_and_serves_audio(api_env: TestClient) -> None:
    assert api_env.get("/api/admin/exercises/ex_beg_1/audio").status_code == 401

    audio = api_env.get("/api/admin/exercises/ex_beg_1/audio", headers=ADMIN_HEADERS)
    assert audio.status_code == 200
    assert audio.headers["content-type"].startswith("audio/wav")
    assert audio.content[:4] == b"RIFF"
    assert audio.headers["cache-control"] == "no-store"

    diagnostics = api_env.get(
        "/api/admin/exercises/ex_beg_1/audio/diagnostics", headers=ADMIN_HEADERS
    )
    assert diagnostics.status_code == 200
    payload = diagnostics.json()
    assert payload["storage_available"] is True
    assert payload["validation_status"] == "valid"
    assert payload["duration"] == pytest.approx(0.5, abs=0.01)
    assert payload["sample_rate"] == 44100
    assert payload["file_size"] > 44
    assert payload["is_silent"] is False
    assert payload["peak_amplitude"] > 0


def test_admin_can_preview_unpublished_audio_but_public_cannot(api_env: TestClient) -> None:
    from app.models.audio_file import AudioFile
    from app.models.exercise import Exercise

    audio_dir = api_env.app.state.testing_audio_dir
    _write_test_wav(audio_dir / "ex_inactive.wav")
    SessionLocal = api_env.app.state.testing_session_local
    with SessionLocal() as db:
        audio = AudioFile(
            id="audio_ex_inactive",
            exercise_id="ex_inactive",
            file_path="audio/generated/ex_inactive.wav",
            file_format="wav",
            duration=0.5,
            sample_rate=44100,
            generation_status="generated",
        )
        db.add(audio)
        db.flush()
        exercise = db.get(Exercise, "ex_inactive")
        exercise.audio_file_id = audio.id
        db.commit()

    # Public access remains restricted to active exercises.
    assert api_env.get("/api/audio/ex_inactive").status_code == 404

    preview = api_env.get(
        "/api/admin/exercises/ex_inactive/audio", headers=ADMIN_HEADERS
    )
    assert preview.status_code == 200
    assert preview.content[:4] == b"RIFF"

    diagnostics = api_env.get(
        "/api/admin/exercises/ex_inactive/audio/diagnostics", headers=ADMIN_HEADERS
    )
    assert diagnostics.json()["validation_status"] == "valid"


def test_admin_audio_missing_is_reported_not_faked(api_env: TestClient) -> None:
    response = api_env.get("/api/admin/exercises/ex_int_1/audio", headers=ADMIN_HEADERS)
    assert response.status_code == 404

    diagnostics = api_env.get(
        "/api/admin/exercises/ex_int_1/audio/diagnostics", headers=ADMIN_HEADERS
    )
    payload = diagnostics.json()
    assert payload["validation_status"] == "missing"
    assert payload["duration"] is None
    assert payload["file_size"] is None

def _create_admin_exercise(client: TestClient, text: str) -> str:
    response = client.post(
        "/api/admin/exercises",
        json={
            "exercise_type": "vocabulary",
            "reference_text": text,
            "meaning": "test meaning",
            "difficulty": "beginner",
        },
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201
    return response.json()["id"]


def _attach_audio(client: TestClient, exercise_id: str, wav_name: str, status: str = "generated") -> None:
    from app.models.audio_file import AudioFile
    from app.models.exercise import Exercise

    audio_dir = client.app.state.testing_audio_dir
    _write_test_wav(audio_dir / wav_name)
    SessionLocal = client.app.state.testing_session_local
    with SessionLocal() as db:
        audio = AudioFile(
            id=f"audio_{exercise_id}",
            exercise_id=exercise_id,
            file_path=f"audio/generated/{wav_name}",
            file_format="wav",
            duration=0.5,
            sample_rate=44100,
            generation_status=status,
        )
        db.add(audio)
        db.flush()
        exercise = db.get(Exercise, exercise_id)
        exercise.audio_file_id = audio.id
        db.commit()


def test_editing_text_invalidates_audio_and_blocks_approval(api_env: TestClient) -> None:
    exercise_id = _create_admin_exercise(api_env, "???")
    _attach_audio(api_env, exercise_id, f"{exercise_id}.wav")

    patched = api_env.patch(
        f"/api/admin/exercises/{exercise_id}",
        json={
            "exercise_type": "vocabulary",
            "reference_text": "??",
            "meaning": "test meaning",
            "difficulty": "beginner",
        },
        headers=ADMIN_HEADERS,
    )
    assert patched.status_code == 200
    assert patched.json()["audio_status"] == "stale"
    assert patched.json()["audio_url"] is None

    approval = api_env.post(
        f"/api/admin/exercises/{exercise_id}/approve", headers=ADMIN_HEADERS
    )
    assert approval.status_code == 409


def test_approval_rejects_silent_audio(api_env: TestClient) -> None:
    exercise_id = _create_admin_exercise(api_env, "???")
    _attach_audio(api_env, exercise_id, f"{exercise_id}.wav")
    audio_path = api_env.app.state.testing_audio_dir / f"{exercise_id}.wav"
    with wave.open(str(audio_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(44100)
        wf.writeframes(b"\x00\x00" * 22050)

    approval = api_env.post(
        f"/api/admin/exercises/{exercise_id}/approve", headers=ADMIN_HEADERS
    )
    assert approval.status_code == 409
    assert "failed validation" in approval.json()["detail"]


def test_approval_blocked_while_tts_job_is_active(api_env: TestClient) -> None:
    from app.models.tts_job import TTSJob

    exercise_id = _create_admin_exercise(api_env, "???")
    _attach_audio(api_env, exercise_id, f"{exercise_id}.wav")
    SessionLocal = api_env.app.state.testing_session_local
    with SessionLocal() as db:
        db.add(TTSJob(id="tts_active_test", exercise_id=exercise_id, status="queued"))
        db.commit()

    approval = api_env.post(
        f"/api/admin/exercises/{exercise_id}/approve", headers=ADMIN_HEADERS
    )
    assert approval.status_code == 409
    assert "generation job" in approval.json()["detail"]

def test_audio_only_filter_requires_generated_status(api_env: TestClient) -> None:
    from app.models.audio_file import AudioFile
    from app.models.exercise import Exercise

    SessionLocal = api_env.app.state.testing_session_local
    with SessionLocal() as db:
        audio = AudioFile(
            id="audio_pending_ex_int_1",
            exercise_id="ex_int_1",
            file_path="audio/generated/ex_int_1.wav",
            file_format="wav",
            duration=0.5,
            sample_rate=44100,
            generation_status="pending",
        )
        db.add(audio)
        db.flush()
        exercise = db.get(Exercise, "ex_int_1")
        exercise.audio_file_id = audio.id
        db.commit()

    listing = api_env.get("/api/exercises", params={"audio_only": "true"})
    assert listing.status_code == 200
    ids = [item["id"] for item in listing.json()["items"]]
    assert ids == ["ex_beg_1"]


def test_meaning_km_is_exposed_as_hint_and_result(api_env: TestClient) -> None:
    from app.models.category import Category
    from app.models.exercise import Exercise
    from sqlalchemy import select

    SessionLocal = api_env.app.state.testing_session_local
    with SessionLocal() as db:
        category = db.scalar(select(Category).where(Category.name == "greetings"))
        db.add(
            Exercise(
                id="ex_meaning_km",
                exercise_type="vocabulary",
                reference_text="???",
                difficulty="beginner",
                category_id=category.id,
                source_dataset="admin_web",
                source_record_id="meaning-test",
                source_metadata={"meaning_km": "water"},
                review_status="approved",
                is_active=True,
            )
        )
        db.commit()

    public = api_env.get("/api/exercises/ex_meaning_km")
    assert public.status_code == 200
    assert public.json()["definition"] == "water"

    session_id = api_env.post("/api/sessions").json()["session_id"]
    submitted = api_env.post(
        "/api/dictation/submit",
        json={
            "session_id": session_id,
            "exercise_id": "ex_meaning_km",
            "submitted_answer": "???",
        },
    )
    assert submitted.status_code == 201
    assert submitted.json()["meaning"] == "water"


def test_public_audio_availability_checks_object_storage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.models.audio_file import AudioFile
    from app.models.category import Category
    from app.models.exercise import Exercise
    from app.services import exercise_service

    exercise = Exercise(
        id="ex_s3",
        exercise_type="sentence",
        reference_text="??????",
        difficulty="beginner",
        category_id=1,
        source_dataset="test",
        source_record_id="s3",
        source_metadata={},
        review_status="approved",
        is_active=True,
    )
    exercise.category = Category(id=1, name="test", display_name="Test")
    exercise.audio_file = AudioFile(
        id="audio_s3",
        exercise_id="ex_s3",
        file_path="s3://khmer-audio/generated/ex_s3.wav",
        file_format="wav",
        duration=0.5,
        sample_rate=48000,
        generation_status="generated",
    )

    monkeypatch.setattr(exercise_service, "_object_audio_available", lambda _: False)
    assert exercise_service.to_public_exercise(exercise, tmp_path).audio_available is False

    monkeypatch.setattr(exercise_service, "_object_audio_available", lambda _: True)
    assert exercise_service.to_public_exercise(exercise, tmp_path).audio_available is True

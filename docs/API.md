# KhmerDictation API Guide

Interactive API docs are available at `/docs` (Swagger UI) and `/redoc`.
Both are **turned off** when `APP_ENV=production`.

## 1. Student Sessions (No Login Needed)

Students do not need an account, email, or password.
The browser creates a random anonymous `session_id` (UUID) and saves it in `localStorage` so progress stays on the same device.

Admin endpoints (`/api/admin/...`) require a Bearer token matching `ADMIN_API_KEY` in `.env`:
`Authorization: Bearer <ADMIN_API_KEY>`

---

## 2. Rate Limits

To prevent abuse, these student endpoints have per-IP rate limits (defined in `backend/app/core/rate_limit.py`):

| Endpoint | Limit |
|---|---|
| `POST /api/dictation/recognize-handwriting` | 30 requests / minute |
| `POST /api/dictation/submit` | 120 requests / minute |
| `POST /api/sessions` | 60 requests / minute |

If a limit is reached, the API returns `429 Too Many Requests` with a `Retry-After: 60` header.

---

## 3. Endpoints

### Health
- `GET /api/health` — Checks if the backend and PostgreSQL database are healthy (`200 OK` or `503`).

### Student Sessions & Progress
- `POST /api/sessions` — Creates a new anonymous learning session.
- `GET /api/sessions/{session_id}` — Loads a session and updates `last_active_at`.
- `GET /api/sessions/{session_id}/history?page=1&page_size=20` — Lists past attempts, newest first.
- `GET /api/sessions/{session_id}/dashboard` — Returns total attempts, completed exercises, average and highest accuracy, and breakdown by difficulty, category, and date.

### Exercises, Voice Models & Audio
- `GET /api/categories` — Lists categories with active exercise counts.
- `GET /api/tts-models` — Lists available TTS voice models (default `openbmb/VoxCPM2` plus any local fine-tuned MMS folders in `models/`).
- `GET /api/exercises?exercise_type=sentence&difficulty=beginner&category=...&audio_only=true&page=1&page_size=12` — Lists active exercises. **Never exposes `reference_text`.**
- `GET /api/exercises/random?exercise_type=...&difficulty=...&category=...` — Returns one random active exercise. **Never exposes `reference_text`.**
- `GET /api/exercises/{exercise_id}` — Returns one active exercise, including `available_models` (generated voice variants). **Never exposes `reference_text`.**
- `GET /api/audio/{exercise_id}` (optional `?model=<model_id>`) — Streams the generated `.wav` audio file from disk or MinIO (`audio/wav`).

### Dictation & Handwriting OCR
- `POST /api/dictation/submit`
  - Body: `{ "session_id": "...", "exercise_id": "...", "submitted_answer": "...", "client_attempt_id": "..." }`
  - Grades the answer against `reference_text` using Khmer-aware Character Error Rate (CER), saves the attempt, and returns `reference_text`, `cer`, `accuracy`, error counts, and detailed character diff.
  - Reusing `client_attempt_id` prevents duplicate records on retry.
- `POST /api/dictation/recognize-handwriting`
  - Body: `{ "image_base64": "...", "line_images_base64": ["..."], "multi_line": false, "join_mode": "auto" }` (up to 12 lines; max 5 MB per image).
  - Runs the CPU Khmer OCR model (`mengheang/khmer-handwritten-ocr`) and returns `{ "text": "...", "line_count": 1, "lines": ["..."], "model_id": "..." }`.

### Admin Endpoints (`Authorization: Bearer <ADMIN_API_KEY>`)
- `GET /api/admin/exercises` — Lists all exercises (including drafts and archived) with `available_models` and TTS job status.
- `GET /api/admin/exercises/{exercise_id}` — Gets details for one exercise.
- `POST /api/admin/exercises` — Creates a new draft exercise.
- `PATCH /api/admin/exercises/{exercise_id}` — Edits an exercise and returns it to draft.
- `DELETE /api/admin/exercises/{exercise_id}` — Archives an exercise.
- `POST /api/admin/exercises/{exercise_id}/generate-audio?model=<model_id>` — Queues a background TTS job in Redis (returns the active job if one is already running for that exercise and model).
- `GET /api/admin/exercises/{exercise_id}/audio?model=<model_id>` — Streams audio for admin preview (works on unpublished drafts).
- `GET /api/admin/exercises/{exercise_id}/audio/diagnostics?model=<model_id>` — Returns real measured WAV stats (duration, sample rate, file size, RMS, peak, silence check, and validation issues).
- `POST /api/admin/exercises/{exercise_id}/approve` — Validates audio and publishes the exercise for students.
- `POST /api/admin/exercises/{exercise_id}/reject` — Marks the exercise rejected and hides it from students.

Every response includes an `X-Request-ID` header for debugging.

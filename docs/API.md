# KhmerDictation Backend API Documentation

FastAPI interactive Swagger UI is available at `/docs` and ReDoc at `/redoc`.
Both are **disabled when `APP_ENV=production`** (along with `/openapi.json`).

## Privacy & Anonymous Sessions (No Authentication)

KhmerDictation MVP does **not** use login, registration, passwords, or JWT authentication.
Students start immediately using an anonymous browser UUID (`session_id`) persisted in `localStorage`.
The `session_id` is strictly an anonymous browser identifier for local-device continuity, not a secure authentication token.

---

## Rate Limits

Because there is no authentication, per-client rate limits protect abuse-prone endpoints.
Limits are keyed by the client IP (right-most `X-Forwarded-For` entry behind the nginx proxy). Docker Compose stores them in Redis; one-process local development defaults to memory:

| Endpoint | Limit |
|---|---|
| `POST /api/dictation/recognize-handwriting` | 30 / minute |
| `POST /api/dictation/submit` | 120 / minute |
| `POST /api/sessions` | 60 / minute |

Exceeding a limit returns `429 Too Many Requests` with `{ "detail": "Too many requests. Please wait a moment and try again." }`
and a `Retry-After: 60` header. Limits are defined in `backend/app/core/rate_limit.py`.

---

## Endpoints

### Health
- `GET /api/health` — Returns service metadata and live PostgreSQL connectivity (`200 OK` or `503 Service Unavailable`).

### Anonymous Sessions & Progress
- `POST /api/sessions` — Creates and persists a new anonymous `learning_sessions` UUID.
- `GET /api/sessions/{session_id}` — Validates UUID format, retrieves the session, and updates `last_active_at`.
- `GET /api/sessions/{session_id}/history?page=1&page_size=20` — Paginated attempt history ordered newest first.
- `GET /api/sessions/{session_id}/dashboard` — Real database aggregates: `total_attempts`, `completed_exercises`, `average_accuracy`, `highest_accuracy`, `accuracy_by_difficulty`, `accuracy_by_category`, `recent_attempts`, and `activity_over_time`.

### Exercises & Audio
- `GET /api/categories` — Lists categories with active exercise counts.
- `GET /api/exercises?exercise_type=sentence&difficulty=beginner&category=greetings&page=1&page_size=12` — Paginated active exercises. **Never returns `reference_text`.**
- `GET /api/exercises/random?exercise_type=...&difficulty=...&category=...` — One random active exercise matching filters. **Never returns `reference_text`.**
- `GET /api/exercises/{exercise_id}` — Single active exercise metadata. **Never returns `reference_text`.**
- `GET /api/audio/{exercise_id}` — Streams pre-generated `.wav` audio from persistent `AUDIO_DIR` (`audio/wav`; 404 when no generated audio exists).

### Dictation Evaluation
- `POST /api/dictation/submit`
  - Request JSON: `{ "session_id": "...", "exercise_id": "...", "submitted_answer": "...", "client_attempt_id": "..." }`. `client_attempt_id` is optional but recommended; reuse it when retrying the same submission to prevent duplicate history records.
  - Evaluates against `reference_text` using Khmer-aware NFC normalization and Unicode code-point Levenshtein alignment (`CER = (S + D + I) / N * 100`, `Accuracy = max(0, 100 - CER)`), persists the attempt in `exercise_attempts`, and returns `reference_text`, `cer`, `accuracy`, `substitutions`, `deletions`, `insertions`, and detailed `error_details`.
- `POST /api/dictation/recognize-handwriting`
  - Request JSON: `{ "image_base64": "...", "line_images_base64": ["..."], "multi_line": false, "join_mode": "auto" }` (provide either `image_base64` or up to 12 `line_images_base64` items; each image is capped at 7M base64 chars / 5 MB decoded).
  - Runs the CPU Khmer handwriting OCR model and returns `{ "text": "...", "line_count": 1, "lines": ["..."], "model_id": "mengheang/khmer-handwritten-ocr" }`. Returns `503` when the OCR model or its dependencies are unavailable on the server.

All API responses include an `X-Request-ID` header. Clients may send a safe request ID for troubleshooting; otherwise the backend generates one.

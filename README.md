# KhmerDictation

[![GitHub Repo](https://img.shields.io/badge/GitHub-Khmer--Dictation-blue?logo=github)](https://github.com/Korngmeng-Taing/Khmer-dictation)

**KhmerDictation** is a web-based Khmer listening, dictation, and spelling evaluation platform. Students listen to prerecorded Khmer audio, type what they hear in Khmer Unicode, submit their answers, and receive automatic character-level spelling feedback—immediately, without registration or login.

---

## Features

- **Immediate Anonymous Access**: No login, registration, passwords, or JWTs. Progress is saved via an anonymous UUID session in `localStorage`.
- **Vocabulary & Sentence Dictation**: Supports Beginner, Intermediate, and Advanced tiers across topic categories.
- **Khmer-Aware Evaluation Engine**:
  - Canonical NFC Unicode normalization with invisible-format-char handling (`U+200B`) while strictly preserving meaningful Khmer signs and diacritics (`ំ`, `ះ`, `់`, `៉`, `៊`, `្`, dependent vowels).
  - `CER = (S + D + I) / N × 100` and `Accuracy = max(0, 100 - CER)`.
  - Pinpoints correct, incorrect, missing, and additional characters alongside UAX #29 grapheme cluster diagnostics.
- **Learning History & Real Progress Charts**: Tracks attempt history, accuracy over time, accuracy by difficulty, performance by category, and unique exercises completed directly from PostgreSQL.
- **Offline VoxCPM2 TTS Pipeline**: Uses pretrained `openbmb/VoxCPM2` with zero-shot voice cloning offline (locally or on Google Colab GPU), never generating audio on student request.

---

## Architecture

```text
React + TypeScript + Vite (Nginx :5173)
        │  HTTP /api/* proxy
        ▼
FastAPI Backend (:8000) ──► Persistent Audio Dir (./audio/generated/*.wav)
        │  SQLAlchemy + Alembic
        ▼
PostgreSQL 16 (:5432, persistent volume khmerdictation_pgdata)

Offline Pipelines (scripts/):
  • Data Prep: custom Khmer CSV (Pandas) ──► data/processed/exercises.json
  • TTS Audio: openbmb/VoxCPM2 (Colab / local) ──► audio/generated/{exercise_id}.wav + manifest.json
```

---

## Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Router, Vitest + React Testing Library
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `regex`, Pytest
- **Database**: PostgreSQL 16 (`psycopg` v3)
- **Data & TTS**: Pandas, PyArrow, Hugging Face Hub, `voxcpm==2.0.3`, `khmer-nltk==1.6`, `soundfile`
- **Deployment**: Docker & Docker Compose

---

## Dataset Sources & Attribution

The project uses prepared/custom Khmer vocabulary and sentence datasets. Exercises are curated from local CSV templates in `data/curated/` and processed into `data/processed/exercises.json` via the data preparation pipeline. No external gated datasets are required; the offline TTS step downloads the public `openbmb/VoxCPM2` model and a curated reference voice from Hugging Face. The optional raw-dataset downloader (`scripts/download_data.py`) can still fetch the DDD text metadata or the gated `khopilot/khmer-lexicon` if you configure `HF_TOKEN`.

---

## Environment Variables (`.env`)

Copy [`.env.example`](.env.example) to `.env`:

```powershell
Copy-Item .env.example .env
```

Key variables:
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT`, `DATABASE_URL`
- `APP_NAME`, `APP_ENV`, `LOG_LEVEL`, `CORS_ORIGINS`, `AUDIO_DIR`
- `FRONTEND_PORT`, `VITE_API_BASE_URL` (used by `npm run dev`; the Docker frontend is served same-origin through nginx)
- `OCR_WARMUP_ENABLED` (warm up the handwriting OCR model at startup)
- `HOST_BIND_ADDRESS` (defaults to `127.0.0.1` for local-only database/API port publishing)
- `SESSION_RETENTION_DAYS` (anonymous session cleanup retention, default `180`)
- `RATE_LIMIT_STORAGE_URI` (use Redis in multi-process deployment; local default is `memory://`)

---

## Quick Start with Docker Compose (Windows PowerShell)

1. **Build and start PostgreSQL, FastAPI backend, and React frontend**:

```powershell
docker compose up -d --build --wait
docker compose ps
```

2. **Run database migrations**:

```powershell
docker compose exec backend alembic upgrade head
```

3. **Prepare exercises, then import them (and generated audio manifest if present)**:

```powershell
# Custom CSV workflow (recommended) - writes data/processed/exercises.json
.\.venv\Scripts\python.exe .\scripts\prepare_custom_csv.py
.\.venv\Scripts\python.exe .\scripts\import_to_db.py --activate-all
```

4. **Access the application**:
   - Web App: `http://localhost:5173`
   - Backend Swagger Docs: `http://localhost:8000/docs`
   - Health Check: `http://localhost:8000/api/health`

5. **Stop services (preserving PostgreSQL volume)**:

```powershell
docker compose down
```

To remove expired anonymous sessions and their attempts, run periodically:

```powershell
.\.venv\Scripts\python.exe .\scripts\cleanup_sessions.py
```

### Admin exercise and TTS workflow

Set `ADMIN_API_KEY`, `MINIO_ROOT_USER`, and `MINIO_ROOT_PASSWORD` in `.env`, then run migrations and start the stack:

```powershell
docker compose up -d --build --wait
docker compose exec backend alembic upgrade head
```

Open `http://localhost:5173/admin`, enter the admin API key, and create a vocabulary or sentence exercise. The exercise starts as a draft. `Generate voice` queues a job in Redis; the `tts-worker` loads VoxCPM2 (and optional `TTS_LORA_WEIGHTS`), validates the WAV, and writes it to the private MinIO bucket. Approve the generated audio to publish the exercise to students.

MinIO Console: `http://localhost:9001`. Keep MinIO private in production and replace the development credentials with restricted service accounts.

The TTS worker is intentionally optional because VoxCPM2 is large and CPU generation is slow. Start it separately when the worker environment is ready:

```powershell
docker compose --profile tts up -d --build tts-worker
docker compose logs -f tts-worker
```

The Colab fine-tuning notebook exports a LoRA adapter, not the full VoxCPM2 model. Extract `khmer_lora.zip` so that `models/khmer_lora/latest` exists. The worker detects that path automatically; otherwise it safely uses the base model. The base model remains cached in the Docker Hugging Face volume.

---

## Data Preparation & Offline Audio Generation (Windows PowerShell)

Set up the Python virtual environment once:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r .\backend\requirements.txt
pip install -r .\scripts\requirements-data.txt
```

### 1. Prepare Exercises (Custom CSV or Hugging Face Datasets)

**Option A — Custom Curated CSV (Recommended for clean Beginner/Intermediate/Advanced levels):**

1. Copy the UTF-8 template and add your Khmer vocabulary and sentences (save as **CSV UTF-8**):

```powershell
Copy-Item .\data\curated\custom_exercises.template.csv .\data\curated\custom_exercises.csv
```

2. Validate, deduplicate, and export `data/processed/exercises.json`:

```powershell
python .\scripts\prepare_custom_csv.py
```

**Option B (optional) — Hugging Face Datasets:** the DDD text metadata is public; the Khmer Lexicon requires gated access and `HF_TOKEN`.

```powershell
python .\scripts\download_data.py --allow-gated-skip
python .\scripts\prepare_data.py
```

Outputs are written to `data/processed/` (`sentences.csv`, `vocabulary.csv`, `exercises.json`, `data_quality_report.json`, `data_quality_report.md`). See [`docs/DATA_PREPARATION.md`](docs/DATA_PREPARATION.md).

### 2. Generate Khmer TTS Audio (Recommended: Google Colab GPU)

- Open [`scripts/colab_generate_tts.ipynb`](scripts/colab_generate_tts.ipynb) in Google Colab (T4/L4 GPU), upload `data/processed/exercises.json`, run all cells, and extract `audio_generated.zip` into `audio/generated/`.
- Or run locally (CPU/GPU, requires `pip install -r .\scripts\requirements-tts.txt`):

```powershell
python .\scripts\generate_tts.py --limit 10 --include-pending
```

### 3. Validate Generated Audio & Seed Database

```powershell
python .\scripts\validate_audio.py
python .\scripts\import_to_db.py --activate-all
```

See [`docs/VOXCPM2_TTS.md`](docs/VOXCPM2_TTS.md) for hardware notes.

---

## Running Automated Tests

### Backend Tests (Pytest)

```powershell
Set-Location .\backend
..\.venv\Scripts\pytest.exe
```

Or inside Docker:

```powershell
docker compose exec backend pytest
```

### Data & TTS Pipeline Tests (Pytest)

```powershell
Set-Location .\scripts
..\.venv\Scripts\pytest.exe
```

### Frontend Tests (Vitest) & Production Build

```powershell
Set-Location .\frontend
npm test
npm run build
```

---

## Documentation

- [`docs/API.md`](docs/API.md) — Backend REST API reference
- [`docs/KHMER_EVALUATION.md`](docs/KHMER_EVALUATION.md) — Khmer Unicode normalization, code-point vs. grapheme analysis, and CER rules
- [`docs/DATA_PREPARATION.md`](docs/DATA_PREPARATION.md) — Dataset schemas, licensing, and quality control
- [`docs/VOXCPM2_TTS.md`](docs/VOXCPM2_TTS.md) — VoxCPM2 TTS setup, voice cloning, and Colab workflow

---

## Known Limitations & Future Improvements

- **Audio Generation**: Batch TTS audio generation is intended for Google Colab GPU (`scripts/colab_generate_tts.ipynb`); exercises without generated `.wav` files in `audio/generated/` display an `"Audio Not Generated Yet"` notice rather than failing.
- **Cross-Device Continuity**: Anonymous `localStorage` sessions do not transfer across different browsers/devices; `learning_sessions` includes a nullable `future_account_ref` column for optional future account linking.
- **Khmer Evaluation**: Character-level comparison cannot automatically accept regional spelling variants unless normalized externally (see [`docs/KHMER_EVALUATION.md`](docs/KHMER_EVALUATION.md)).

---

## Contributing

Contributions are welcome! Please open an issue or pull request on [GitHub](https://github.com/Korngmeng-Taing/Khmer-dictation).

1. Fork the repo
2. Create a feature branch (`git checkout -b feature/your-feature`)
3. Commit your changes (`git commit -m "feat: add your feature"`)
4. Push to the branch (`git push origin feature/your-feature`)
5. Open a pull request

---

## License

This project is for educational and open-source use. Dataset sources retain their original licenses (see [Dataset Sources & Attribution](#dataset-sources--attribution)).

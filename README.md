# KhmerDictation

[![GitHub Repo](https://img.shields.io/badge/GitHub-Khmer--Dictionary-blue?logo=github)](https://github.com/Korngmeng-Taing/Khmer-dictionary)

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
- **Offline VoxPocket TTS Pipeline**: Uses pretrained `muyleanging/VoxPocket-TTS-Khmer` offline (locally or on Google Colab GPU), never generating audio on student request.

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
  • Data Prep: DDD Khmer Speech + Khmer Lexicon (Pandas) ──► data/processed/exercises.json
  • TTS Audio: VoxPocket-TTS-Khmer (Colab / local) ──► audio/generated/{exercise_id}.wav + manifest.json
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

1. **DDD Khmer Speech Dataset**
   - Source: [`KrorngAI/DDD-Cambodia-khmer-speech-dataset-parquet-000-159-en-translate`](https://huggingface.co/datasets/KrorngAI/DDD-Cambodia-khmer-speech-dataset-parquet-000-159-en-translate)
   - License: `CC-BY-SA-4.0`
   - Attribution: **Digital Divide Data Cambodia (DDD-Cambodia)**; English translations via **TranslateKH** (KHUN Kimang).
   - Note: Only transcript and metadata columns are extracted; original DDD audio is never downloaded or used for TTS training.

2. **Khmer Lexicon Dataset**
   - Source: [`khopilot/khmer-lexicon`](https://huggingface.co/datasets/khopilot/khmer-lexicon)
   - License: `CC-BY-4.0`
   - Access: **Gated on Hugging Face**. Accept the dataset terms on Hugging Face and set `HF_TOKEN=hf_...` in `.env` before downloading.

3. **Pretrained TTS Model**
   - Model: [`muyleanging/VoxPocket-TTS-Khmer`](https://huggingface.co/muyleanging/VoxPocket-TTS-Khmer) (`Apache-2.0`, built on `openbmb/VoxCPM1.5`).
   - Used strictly for offline inference; never trained or fine-tuned on DDD audio.

---

## Environment Variables (`.env`)

Copy [`.env.example`](.env.example) to `.env`:

```powershell
Copy-Item .env.example .env
```

Key variables:
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT`, `DATABASE_URL`
- `APP_NAME`, `APP_ENV`, `LOG_LEVEL`, `CORS_ORIGINS`, `AUDIO_DIR`
- `FRONTEND_PORT`, `VITE_API_BASE_URL`
- `HF_TOKEN` (required only for downloading gated `khopilot/khmer-lexicon`)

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

3. **Import curated exercises (and generated audio manifest if present)**:

```powershell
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

**Option B — Public/Gated Hugging Face Datasets (DDD Khmer Speech + Khmer Lexicon):**

```powershell
python .\scripts\download_data.py --max-ddd-shards 4 --allow-gated-skip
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

See [`docs/VOXPOCKET_TTS.md`](docs/VOXPOCKET_TTS.md) for hardware notes.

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
- [`docs/VOXPOCKET_TTS.md`](docs/VOXPOCKET_TTS.md) — VoxPocket TTS inspection and Colab workflow

---

## Known Limitations & Future Improvements

- **Gated Lexicon Access**: `khopilot/khmer-lexicon` requires an authenticated Hugging Face `HF_TOKEN` after accepting dataset terms; until supplied, only DDD sentence exercises are populated.
- **Audio Generation**: Batch VoxPocket audio generation is intended for Google Colab GPU (`scripts/colab_generate_tts.ipynb`); exercises without generated `.wav` files in `audio/generated/` display an `"Audio Not Generated Yet"` notice rather than failing.
- **Cross-Device Continuity**: Anonymous `localStorage` sessions do not transfer across different browsers/devices; `learning_sessions` includes a nullable `future_account_ref` column for optional future account linking.
- **Khmer Evaluation**: Character-level comparison cannot automatically accept regional spelling variants unless normalized externally (see [`docs/KHMER_EVALUATION.md`](docs/KHMER_EVALUATION.md)).

---

## Contributing

Contributions are welcome! Please open an issue or pull request on [GitHub](https://github.com/Korngmeng-Taing/Khmer-dictionary).

1. Fork the repo
2. Create a feature branch (`git checkout -b feature/your-feature`)
3. Commit your changes (`git commit -m "feat: add your feature"`)
4. Push to the branch (`git push origin feature/your-feature`)
5. Open a pull request

---

## License

This project is for educational and open-source use. Dataset sources retain their original licenses (see [Dataset Sources & Attribution](#dataset-sources--attribution)).

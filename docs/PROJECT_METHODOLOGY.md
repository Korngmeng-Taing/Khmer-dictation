# KhmerDictation — Project Methodology

## 1. What This Project Does

**KhmerDictation** is a web app for practicing Khmer listening, spelling, typing, and handwriting.

- A student picks a vocabulary or sentence exercise by difficulty (**Beginner**, **Intermediate**, **Advanced**).
- The student listens to Khmer audio (and can switch voice models if more than one model was generated for that exercise).
- The student submits an answer by **typing** or by **drawing Khmer handwriting** on a canvas.
- The backend grades the answer against the hidden reference text and shows exact mistakes (wrong, missing, or extra Khmer letters, vowels, subscripts, and diacritics).
- Progress is saved per anonymous browser session (no login or password needed).
- Teachers/admins sign in to `/admin` with an API key to create exercises, pick a TTS model, generate and listen to audio, inspect audio quality, and approve exercises for students.

---

## 2. How the System Works (Architecture)

The project runs with **Docker Compose** using 6 services:

```mermaid
flowchart LR
    B["Student / Admin Browser (React + Tailwind)"] --> N["Frontend (Nginx)"]
    N -->|/api/*| API["Backend API (FastAPI + CPU OCR)"]
    API --> PG["PostgreSQL Database"]
    API --> R["Redis Job Queue"]
    API --> M["MinIO Audio Storage"]
    R --> W["TTS Worker (VoxCPM2 + LoRA / Meta MMS)"]
    W --> M
    W --> PG
```

1. **Frontend (`frontend/`)**: React + TypeScript + Vite single-page app served by Nginx. Supports English and Khmer UI.
2. **Backend API (`backend/`)**: FastAPI server that manages sessions, exercises, grading, handwriting OCR, admin tools, and audio streaming.
3. **Database (PostgreSQL + Alembic)**: Stores categories, exercises, audio files (one row per exercise + model), TTS jobs, anonymous sessions, and student attempts.
4. **Job Queue (Redis)**: Holds background voice-generation jobs so slow TTS work never freezes the web page.
5. **Object Storage (MinIO)**: Stores all generated `.wav` audio files (`s3://khmer-audio/generated/...`).
6. **TTS Worker (`tts_worker/`)**: Background worker that pulls jobs from Redis, loads the chosen TTS model, generates a `.wav` file, checks that the audio is valid (not empty or silent), uploads it to MinIO, and updates PostgreSQL.

---

## 3. Tools and Libraries Used

| Part | Tools |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, React Router, Vitest |
| **Backend** | Python 3.12, FastAPI, Uvicorn, SQLAlchemy, Alembic, Pydantic, SlowAPI, Pytest |
| **Database & Storage** | PostgreSQL 16, Redis 7, MinIO |
| **TTS & Audio** | PyTorch 2.6, `voxcpm` 2.0.3, Hugging Face `transformers`, `khmer-nltk`, `soundfile`, `scipy`, `safetensors` |
| **Handwriting OCR** | PyTorch 2.6, TorchVision, Pillow, OpenCV (`mengheang/khmer-handwritten-ocr`) |
| **Fine-Tuning** | Google Colab (T4 GPU), `OpenBMB/VoxCPM` LoRA trainer, `ylacombe/finetune-hf-vits`, Hugging Face `datasets` |
| **Deployment** | Docker and Docker Compose |

---

## 4. How Exercises and Speech Data Are Created

### Exercises (Created in `/admin`)
- All exercises in the live app are created directly through the **`/admin` web page** (`source_dataset = "admin_web"`).
- An admin enters the Khmer reference text (and optional Khmer meaning for vocabulary), selects the type (`vocabulary` or `sentence`) and difficulty (`beginner`, `intermediate`, or `advanced`), and saves it as a draft.
- From `/admin`, the admin chooses a TTS model (`openbmb/VoxCPM2` + LoRA or local fine-tuned MMS such as `mms-khm-6753-v6-checkpoint-800`), clicks **Generate voice**, previews the audio and its quality diagnostics, and clicks **Approve** to publish it to students.
- All generated `.wav` files are stored in **MinIO** (`s3://khmer-audio/generated/...`).
- Current live database snapshot: **20 exercises** created in `/admin` (**17 vocabulary**, **3 sentences**; **9 beginner**, **6 intermediate**, **5 advanced**), with audio stored in MinIO.

### Speech Data for Fine-Tuning
- Both Colab fine-tuning notebooks use **`deepdml/openslr42-khmer-tts`** (a Hugging Face mirror of Google's OpenSLR-42 Khmer speech dataset, CC BY-SA 4.0).
- Audio clips are resampled, trimmed of silence, checked for valid length and volume, and paired with cleaned Khmer transcripts.

---

## 5. AI Models Used in This Project

### 1. Primary Voice Model: `openbmb/VoxCPM2` + Khmer LoRA (48 kHz)
- **What it is**: A multilingual 2B-parameter TTS model that already knows Khmer and outputs clear **48 kHz** audio.
- **Voice Cloning**: Uses a short reference clip (`woman-2` by default) cached once so the voice stays consistent across exercises.
- **Text Prep (`scripts/tts_pipeline/synthesizer.py`)**: Expands Khmer/Arabic numbers, dates, and times into spoken Khmer words, expands the repetition mark (`ៗ`), splits long text into short chunks (`<= 110` characters), reads vocabulary words twice with a short pause, and normalizes volume.
- **Fine-Tuning Method (`scripts/VoxCPM2_Khmer_T4.ipynb`)**:
  - Fine-tuned on a free **Google Colab T4 GPU (15 GB VRAM)** using **LoRA** (Low-Rank Adaptation) on OpenSLR-42 Khmer speech clips (`<= 5` seconds).
  - LoRA settings (`models/khmer_lora/latest/lora_config.json`): rank `r = 8`, `alpha = 16`, `dropout = 0.05` on LM and DiT attention layers (`q_proj`, `k_proj`, `v_proj`, `o_proj`).
  - Training settings: `batch_size = 1`, `grad_accum_steps = 4`, `learning_rate = 1e-4`, `warmup_steps = 15`, `max_steps = 200`, FP16 precision patch for T4 GPUs.
  - Result: An **18.1 MB** LoRA adapter (`models/khmer_lora/latest/lora_weights.safetensors`, 384 LoRA parameters) loaded automatically by `tts-worker` on top of `openbmb/VoxCPM2`.

### 2. Lightweight Voice Model: Meta `facebook/mms-tts-khm` & Fine-Tuned MMS (`mms-khm-6753-v6-checkpoint-800`, 16 kHz)
- **What it is**: Meta's small **16 kHz** VITS model for Khmer (~145 MB). It runs in **under 1 second on CPU**, making it much faster than VoxCPM2 on CPU-only machines.
- **Deployed Fine-Tuned Checkpoint (`models/mms-khm-6753-v6-checkpoint-800/`)**:
  - Fine-tuned from `facebook/mms-tts-khm` on OpenSLR-42 speaker `6753` (`ylacombe/finetune-hf-vits`, checkpoint 800, ~145 MB `model.safetensors`).
  - Bundles its own `normalize.py` (`clean_khmer_text` keeping phrase breaks at punctuation) and tuned `config.json` (`speaking_rate = 1.06`, `noise_scale = 0.55`, `noise_scale_duration = 0.35`), which `MmsVitsBackend` loads automatically.
- **Inference Pipeline (`MmsVitsBackend`)**:
  - Expands Khmer/Arabic digits into Khmer words first, then uses the model's bundled `normalize.py` when present (or `khmer-nltk` word spacing for base `facebook/mms-tts-khm`).
  - Applies DC-offset removal, an **80 Hz high-pass filter**, and 10 ms edge fades to remove low rumble and clicks.
- **Auto-Discovery**: Any exported fine-tuned MMS folder placed in `models/` is detected automatically by the backend and worker without code changes.

### 3. Handwriting Recognition Model: `mengheang/khmer-handwritten-ocr`
- Implemented in `backend/app/services/handwriting_ocr_service.py`.
- Runs on **CPU** (no GPU required).
- Accepts canvas drawings as base64 images (up to 5 MB), places strokes on a clean white background, crops empty margins, supports multi-line writing, and returns Khmer text for the student to review and submit.

---

## 6. How Khmer Dictation Answers Are Graded

Implemented in `backend/app/services/khmer_evaluator.py`:

1. **Fair Text Cleaning**:
   - Converts text to standard Unicode **NFC** form.
   - Removes invisible zero-width characters (`U+200B`, `U+200C`, `U+200D`, `U+FEFF`, `U+00AD`) that different keyboards insert differently.
   - Fixes visually identical typing orders (for example `េ + ា` → `ោ`, `ំ + ា` → `ាំ`, and register shifter order before vowels).
   - Keeps all real Khmer vowels, subscript coengs (`្`), and diacritics intact.
2. **Error Calculation**:
   - Compares the student's text and reference text character-by-character (NFC code points) using Levenshtein edit distance to count **substitutions (`S`)**, **deletions (`D`)**, and **insertions (`I`)**.
   - Formulas:
     $$\text{CER} = \frac{S + D + I}{N} \times 100\%, \qquad \text{Accuracy} = \max(0, 100 - \text{CER})$$
   - Shows readable labels for missing or wrong combining marks (for example `្ (Coeng subscript)` or `ំ (Nikahit)`).

---

## 7. Audio Quality Checks & Admin Workflow

Before any generated voice is saved, `scripts/tts_pipeline/validator.py` and `backend/app/services/audio_validation.py` check:
- File exists and is valid uncompressed PCM WAV.
- Audio is not empty, silent (RMS check), or corrupt.
- Duration, sample rate, channels, RMS energy, and peak amplitude are measured and shown in the Admin **Audio diagnostics** panel.

Admins can:
- Create, edit, approve, reject, or archive exercises in `/admin`.
- Choose which TTS model to generate voice with (globally or per exercise).
- Listen to each model's audio, download it, or regenerate it.
- Duplicate jobs for the same exercise and model are blocked automatically while a job is already queued or running.

---

## 8. Verification & Results

### Automated Tests
| Test Suite | Command | Result |
|---|---|---|
| **Backend API & Grading (Docker)** | `docker compose exec backend pytest` | **32 passed** |
| **Frontend UI & Build** | `npm test -- --run` & `npm run build` | **7 passed**, clean production build |

### Model Trade-Off Summary
| Model | Sample Rate | Speed on CPU | Voice Quality | Role in App |
|---|---|---|---|---|
| **`openbmb/VoxCPM2 + LoRA`** | 48 kHz | Slow (~2–4 min/clip) | Very clear, natural Khmer | Default primary voice |
| **`mms-khm-6753-v6-checkpoint-800`** *(local fine-tuned MMS)* | 16 kHz | Fast (< 1 sec/clip) | Lower clarity (16 kHz ceiling) | Fast secondary voice |

### Known Limitations
- **VoxCPM2 CPU Speed**: Without a GPU, generating new VoxCPM2 audio takes a few minutes per exercise (once generated and stored in MinIO, student playback is instant).
- **Meta MMS Audio Ceiling**: Meta MMS is fixed at 16 kHz, so even after fine-tuning it is less crisp than 48 kHz VoxCPM2.
- **Spelling Variants**: Traditional spelling variants (such as `អោយ` vs. `ឲ្យ`) are graded literally against the exercise's saved reference text.

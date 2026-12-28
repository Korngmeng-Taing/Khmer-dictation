# Khmer TTS Models & Voice Generation Guide

KhmerDictation supports **multiple TTS models** in `tts_worker` and `/admin`:

1. **`openbmb/VoxCPM2` + Khmer LoRA (Default, 48 kHz)** — Best voice clarity.
2. **Local Fine-Tuned MMS Models (16 kHz)** — Lightweight and fast (< 1 second on CPU). Any Hugging Face `VitsModel` folder placed inside `models/<model-name>/` (such as `models/mms-khm-6753-v6-checkpoint-800/`) is detected automatically.

---

## 1. VoxCPM2 + Khmer LoRA (Default Model)

- **Base Model**: [`openbmb/VoxCPM2`](https://huggingface.co/openbmb/VoxCPM2) (`Apache-2.0`, native Khmer, 48 kHz).
- **LoRA Adapter**: Stored in `models/khmer_lora/latest/` (`lora_weights.safetensors` + `lora_config.json`) and configured via `TTS_LORA_WEIGHTS` in `.env`. The Docker `tts-worker` loads this path automatically.
- **Reference Voice**: Uses zero-shot voice cloning from a short reference clip (`woman-2` by default; also supports `woman-1`, `man-1`, or a custom WAV + transcript).
- **How Text Is Prepared (`scripts/tts_pipeline/synthesizer.py`)**:
  - Splits long text into chunks of up to `110` characters with `0.18 s` pauses.
  - Expands numbers, dates, and times into spoken Khmer words.
  - Expands the repetition mark (`ៗ`).
  - Reads vocabulary words **twice** with a `0.45 s` pause.
  - Normalizes volume to `0.85` peak and saves as 16-bit PCM `.wav`.
- **Fine-Tuning Notebook**: [`scripts/VoxCPM2_Khmer_T4.ipynb`](../scripts/VoxCPM2_Khmer_T4.ipynb) trains a Khmer LoRA adapter on a Colab T4 GPU using OpenSLR-42 speech clips.

---

## 2. Meta MMS (`facebook/mms-tts-khm`) & Local MMS Fine-Tunes

- **Base Model**: [`facebook/mms-tts-khm`](https://huggingface.co/facebook/mms-tts-khm) (`CC-BY-NC-4.0`, 16 kHz VITS).
- **Inference Cleanup (`MmsVitsBackend`)**:
  - Adds spaces between Khmer words with `khmer-nltk` and removes punctuation not in MMS's vocabulary.
  - Uses dictation settings (`MMS_SPEAKING_RATE=0.88`, `MMS_NOISE_SCALE=0.40`, `MMS_NOISE_SCALE_DURATION=0.50` in `.env`).
  - Applies an 80 Hz high-pass filter and 10 ms edge fades to keep output clean.
- **Fine-Tuning Notebook**: [`scripts/Khmer_MMS_v3.ipynb`](../scripts/Khmer_MMS_v3.ipynb) fine-tunes Meta MMS on one clean OpenSLR-42 speaker on Colab T4 and compares every checkpoint against Base MMS using Khmer ASR CER.
- **Adding a Fine-Tuned MMS Model**: Unzip the exported model folder into `models/<your-model-name>/` (containing `config.json`, `model.safetensors`, `vocab.json`, `tokenizer_config.json`, `special_tokens_map.json`). It appears automatically in `/admin` and on the student page.

---

## 3. Generating Voices

### Option A: In the Web Admin Panel (Recommended)
1. Start Docker with the TTS worker:
   ```powershell
   docker compose --profile tts up -d --build
   ```
2. Open `/admin`, choose a **Voice model**, and click **Generate voice** on any exercise.
3. Preview the audio and check **Audio diagnostics** before clicking **Approve**.

### Option B: Batch Script Inside Docker `tts-worker`

If you ever want to run batch synthesis from the command line without installing local Python packages, run it inside the `tts-worker` container:

```powershell
docker compose --profile tts exec tts-worker python /app/scripts/generate_tts.py --help
```

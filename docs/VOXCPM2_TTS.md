# VoxCPM2 Khmer TTS Integration

## Model Summary

- **Model**: [`openbmb/VoxCPM2`](https://huggingface.co/openbmb/VoxCPM2) (`Apache-2.0`, 2B parameters, native Khmer `km`, 48 kHz studio output)
- **Voice**: Zero-shot **Ultimate Cloning** from a short reference clip — no fine-tuned checkpoint is used in production (`lora_weights: null` in `audio/generated/manifest.json`)
- **Reference voices** (downloaded from the [`muyleanging/VoxPocket-TTS-Demo`](https://huggingface.co/spaces/muyleanging/VoxPocket-TTS-Demo) Space):
  - `woman-2` (default) — clean curated Khmer female voice #2
  - `woman-1` — clean curated Khmer female voice #1
  - `man-1` — clean curated Khmer male voice #1
  - or a custom `--ref-wav` + `--prompt-text` pair (recommended for best/most consistent classroom voice)
- **Auditioning voices**: the Colab notebook's **Step 6** synthesizes the same sentence with every available voice (3 curated + N OpenSLR speakers from `deepdml/openslr42-khmer-tts` + optional custom WAV), plays them individually and as one combined file, and **Step 7** applies the chosen name. Set `INCLUDE_OPENSLR = False` for the curated voices only.
- **Voice quality tip**: for dictation, prefer a clean native-Khmer reference (no room noise/music), steady pace, and an exact transcript. Re-audition a few real exercises before regenerating the full batch.
- **Python & Dependencies**: Python >= 3.10 (verified on 3.12.7), `voxcpm==2.0.3`, `torch>=2.5.0`, `khmer-nltk==1.6`, `soundfile`, `numpy`, `huggingface_hub`
- **Inference API** (built once per batch, then reused):

```python
model = VoxCPM.from_pretrained(
    hf_model_id="openbmb/VoxCPM2",
    load_denoiser=False,
    optimize=False,
    device=...,                 # "cuda" or "cpu"
    lora_weights_path=None,     # optional LoRA adapter (not used by default)
)
prompt_cache = model.tts_model.build_prompt_cache(
    prompt_text=prompt_text,
    prompt_wav_path=str(ref_wav),
    reference_wav_path=str(ref_wav),
)
model.tts_model._generate_with_prompt_cache(
    target_text=chunk,
    prompt_cache=prompt_cache,
    min_len=2, max_len=350,
    inference_timesteps=12,
    cfg_value=2.0,              # 2.2 for vocabulary items
    retry_badcase=True,         # False for vocabulary items
    streaming=False,
)
```

- **Generation parameters** (documented for `scripts/tts_pipeline/synthesizer.py`; the Colab notebook is a lighter, independently maintained variant):
  - Text chunks capped at `110` characters (`MAX_PART_CHARS = 110`)
  - `0.18 s` pause between chunks, `0.35 s` silence padding at both edges
  - Vocabulary items are read **twice** with a `0.45 s` pause, at `cfg_value=2.2`
  - Numbers/dates/times are expanded to Khmer words before synthesis (e.g. `1,000`, `7:30`, `12/05/2026`) so dictation audio is speakable
  - Output peak-normalized to `0.85`, written as 16-bit PCM WAV
- **Hardware Requirements**:
  - Inference fits on a free Colab T4 (~8 GB VRAM) and runs on CPU (slow) as fallback
  - The Colab fine-tuning notebook exports a LoRA adapter only. Extract it to `models/khmer_lora/latest`; the Docker worker detects that path automatically. The complete base VoxCPM2 model is still required and is cached in the Docker Hugging Face volume.

---

## Offline Batch Workflow (Windows PowerShell)

1. Install TTS dependencies in `.venv`:

```powershell
.\.venv\Scripts\Activate.ps1
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124
pip install -r .\scripts\requirements-tts.txt
```

2. Generate audio for exercises (add `--include-pending` before manual review approval if testing):

```powershell
python .\scripts\generate_tts.py --limit 10 --include-pending
```

Useful options:

| Flag | Default | Purpose |
| --- | --- | --- |
| `--voice-source` | `woman-2` | Curated clone voice (`woman-1`, `woman-2`, `man-1`) |
| `--ref-wav` / `--prompt-text` | — | Clone a custom reference WAV (transcript required) |
| `--lora-weights` | — | Optional LoRA checkpoint directory |
| `--steps` | `12` | Diffusion inference steps (10–15) |
| `--cfg-value` | `2.0` | Guidance scale for sentence chunks |
| `--seed` | `42` | Base random seed for reproducible generation |
| `--model-id` | `openbmb/VoxCPM2` | Any compatible VoxCPM/VoxCPM2 Hub repo |

Outputs:
- `audio/generated/{exercise_id}.wav`
- `audio/generated/manifest.json` (records `model_id`, `voice_source`, `lora_weights`, and generation params)
- `audio/generated/generation.log`

3. Validate generated WAV files:

```powershell
python .\scripts\validate_audio.py
```

Outputs:
- `audio/generated/validation_report.json` (includes per-file issues and non-fatal warnings such as long leading/trailing silence)

4. Alternative Google Colab Workflow (recommended for large batches):
   Open [`scripts/colab_generate_tts.ipynb`](../scripts/colab_generate_tts.ipynb) in Google Colab (GPU runtime), upload `data/processed/exercises.json`, run all cells, and extract `audio_generated.zip` into `audio/generated/`.
   - **Step 6** auditions every available speaker; set `VOICE_SOURCE` in **Step 7** to the one you liked.
   - Output includes `voice_source` and generation params in `manifest.json` so the batch is traceable.

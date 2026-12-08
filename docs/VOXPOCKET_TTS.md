# VoxPocket Khmer TTS Integration

## Model Inspection Summary

- **Model**: [`muyleanging/VoxPocket-TTS-Khmer`](https://huggingface.co/muyleanging/VoxPocket-TTS-Khmer) (`Apache-2.0`, fine-tuned from `openbmb/VoxCPM1.5`)
- **Parameters**: `801.7M` (`model.safetensors` ~`3.2 GB`, `audiovae.pth` `346 MB`)
- **Sample Rate**: `44,100 Hz` (`44.1 kHz`)
- **Python & Dependencies**: Python `>= 3.10` (verified on `3.12.7`), `voxcpm==2.0.3`, `torch>=2.5.0`, `torchaudio>=2.5.0`, `khmer-nltk==1.6`, `soundfile`, `numpy`
- **Inference API**:
  - `VoxCPM.from_pretrained(hf_model_id="muyleanging/VoxPocket-TTS-Khmer", load_denoiser=False, optimize=False, device=...)`
  - `model.generate(text="(<voice_design>)<khmer_text>", cfg_value=2.0, inference_timesteps=10)`
- **Hardware Requirements**:
  - Model card reports `3.8 GB` peak GPU VRAM on short text (`6.3 GB` on long text) and `1.9 GB` CPU RAM.
  - Because text chunks are capped at `110` characters (`MAX_PART_CHARS = 110`) and generated offline, both CUDA GPUs (`>= 4–6 GB` VRAM) and CPU fallback are supported. For bulk generation on laptops with `4 GB` VRAM (e.g., RTX 3050 Laptop), Google Colab T4 (`scripts/colab_generate_tts.ipynb`) provides a fast alternative.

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

Outputs:
- `audio/generated/{exercise_id}.wav`
- `audio/generated/manifest.json`
- `audio/generated/generation.log`

3. Validate generated WAV files:

```powershell
python .\scripts\validate_audio.py
```

Outputs:
- `audio/generated/validation_report.json`

4. Alternative Google Colab Workflow:
   Open [`scripts/colab_generate_tts.ipynb`](../scripts/colab_generate_tts.ipynb) in Google Colab (GPU runtime), upload `data/processed/exercises.json`, run all cells, and extract `audio_generated.zip` into `audio/generated/`.

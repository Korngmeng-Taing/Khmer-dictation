# KhmerDictation Data Preparation Guide

## 1. Datasets & Licensing

The default workflow uses a local curated CSV (`data/curated/custom_exercises.csv`) and needs **no external datasets or gated access**. The raw Hugging Face datasets below are optional and only used by `download_data.py` / `prepare_data.py`.

### A. (optional) DDD Khmer Speech Dataset
- **Source**: `KrorngAI/DDD-Cambodia-khmer-speech-dataset-parquet-000-159-en-translate`
- **License**: `CC-BY-SA-4.0`
- **Attribution**: Digital Divide Data Cambodia (DDD-Cambodia); English translations via TranslateKH (KHUN Kimang).
- **Inspected Schema** (`default/train`, 59,994 rows across 34 Parquet shards):
  - `audio` (`Audio(16000)`) — **explicitly excluded during download** via Parquet column projection.
  - `transcript` (`string`)
  - `speaker_id` (`string`)
  - `topic` (`string`)
  - `subtopic` (`string`)
  - `paragraph_id` (`int64`)
  - `sentence_id` (`string`)
  - `duration` (`float64`)
  - `en_translate` (`string`)
- **Restriction**: Original DDD audio is never downloaded or used for TTS training or playback.

### B. (optional, gated) Khmer Lexicon Dataset
- **Source**: `khopilot/khmer-lexicon`
- **License**: `CC-BY-4.0`
- **Access Status**: **Gated** on Hugging Face.
- **Setup**:
  1. Log in to Hugging Face and request/accept access at `https://huggingface.co/datasets/khopilot/khmer-lexicon`.
  2. Create a read-only Hugging Face access token and set `HF_TOKEN=hf_...` in `.env` (never commit `.env`).
  3. Re-run `download_data.py --dataset lexicon` and `prepare_data.py`.

---

## 2. Cleaning, Normalization & Classification Rules

1. **Unicode Normalization**: `unicodedata.normalize("NFC", text)` plus outer/repeated whitespace normalization. All meaningful Khmer signs, vowels, coeng subscripts (`្`), and diacritics are preserved without rewriting reference sentences.
2. **Invalid Text Filtering**: Rejects empty values, HTML/URLs, control or Unicode replacement characters (`\uFFFD`), strings with no Khmer characters, strings with `< 65%` Khmer ratio (excluding punctuation/whitespace) for sentences (`< 80%` for vocabulary), and malformed coeng sequences (`\u17D2` not followed by a valid base consonant/independent vowel).
3. **Length Filtering**: Sentences must have between `8` and `180` visible characters; vocabulary entries must have `<= 40` visible characters, `1–3` tokens, and no sentence-ending punctuation.
4. **Deduplication**: Exact canonical normalized-text deduplication while recording duplicate counts.
5. **Difficulty Assignment**:
   - Sentences: `beginner` (`<= 50` visible chars and `<= 7` coengs), `intermediate` (`<= 95` visible chars and `<= 15` coengs), `advanced` (above those thresholds).
   - Vocabulary: `beginner` (no spaces, not starting with `ការ`, `<= 10` visible chars, `<= 2` coengs, 1–2 syllables), `intermediate` (`<= 22` visible chars and `<= 5` coengs), `advanced` (above those thresholds).
6. **Review Status**: Every exported item starts with `review_status = "pending_review"` so educational suitability can be audited before activation.

---

## 3. Running on Windows PowerShell

Activate the Python virtual environment and install data dependencies:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r .\scripts\requirements-data.txt
```

### Run Unit Tests

```powershell
Set-Location .\scripts
pytest
```

### Download & Inspect Raw Datasets

Download DDD text/metadata shards (excluding audio) and attempt Lexicon (or add `--allow-gated-skip` if `HF_TOKEN` is not yet configured):

```powershell
python .\scripts\download_data.py --max-ddd-shards 8 --allow-gated-skip
```

### Clean, Classify & Export

```powershell
python .\scripts\prepare_data.py
```

Outputs are written to `data/processed/`:
- `sentences.csv`
- `vocabulary.csv`
- `exercises.json`
- `data_quality_report.json`
- `data_quality_report.md`

---

## 4. Custom Curated CSV Workflow (Alternative to Raw Datasets)

If you prefer to curate your own clean Khmer vocabulary and sentences with exact `beginner` / `intermediate` / `advanced` levels:

1. Copy the template to `data/curated/custom_exercises.csv`:

```powershell
Copy-Item .\data\curated\custom_exercises.template.csv .\data\curated\custom_exercises.csv
```

2. Edit `data/curated/custom_exercises.csv` and save as **CSV UTF-8** with columns:
   - `exercise_type`: `vocabulary` or `sentence`
   - `difficulty`: `beginner`, `intermediate`, or `advanced`
   - `reference_text`: exact Khmer text
   - `meaning`: optional English translation or Khmer definition
   - `review_status`: `approved` or `pending_review`

3. Validate, deduplicate, and export `data/processed/exercises.json`:

```powershell
python .\scripts\prepare_custom_csv.py
```

4. Generate audio in Google Colab (`scripts/colab_generate_tts.ipynb`), extract `.wav` files into `audio/generated/`, and import into PostgreSQL:

```powershell
python .\scripts\validate_audio.py
python .\scripts\import_to_db.py --activate-all
```

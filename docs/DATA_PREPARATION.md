# Data Preparation Guide

## 1. Main Way: Create Exercises in `/admin`

In normal use, you do **not** need CSV files or external datasets.
Open `/admin`, sign in with `ADMIN_API_KEY`, create any vocabulary or sentence exercise, choose a voice model, click **Generate voice**, listen to the audio, and click **Approve** to publish it. All generated audio is saved automatically in MinIO.

---

## 2. Optional Way: Bulk Import from a Custom CSV

If you ever want to bulk-import many exercises from a CSV file (`data/curated/custom_exercises.csv`):

1. Copy the template file:

```powershell
Copy-Item .\data\curated\custom_exercises.template.csv .\data\curated\custom_exercises.csv
```

2. Edit `data/curated/custom_exercises.csv` and save it as **CSV UTF-8** with these columns:
   - `exercise_type`: `vocabulary` or `sentence`
   - `difficulty`: `beginner`, `intermediate`, or `advanced`
   - `reference_text`: exact Khmer text
   - `meaning`: optional English or Khmer meaning
   - `review_status`: `approved` or `pending_review`

3. Clean, check for duplicates, and export `data/processed/exercises.json` (requires Python with `scripts/requirements-data.txt` if run outside Docker):

```powershell
python .\scripts\prepare_custom_csv.py
```

4. Generate or validate audio, then import into PostgreSQL:

```powershell
python .\scripts\generate_tts.py --include-pending
python .\scripts\validate_audio.py
python .\scripts\import_to_db.py --activate-all
```

*(You can also add exercises and generate voices directly in the `/admin` web page.)*

---

## 2. Optional Way: Hugging Face Text Datasets

If you want to build exercises from public Hugging Face datasets instead of a custom CSV, you can use `download_data.py` and `prepare_data.py`.

### A. DDD Khmer Speech Dataset (Text Only)
- **Source**: `KrorngAI/DDD-Cambodia-khmer-speech-dataset-parquet-000-159-en-translate` (`CC-BY-SA-4.0`)
- **Note**: Only text and metadata columns are downloaded. The original audio column is skipped and never used.

### B. Khmer Lexicon Dataset (Gated)
- **Source**: `khopilot/khmer-lexicon` (`CC-BY-4.0`)
- **Setup**: Request access on Hugging Face, add `HF_TOKEN=hf_...` to `.env`, then run `download_data.py --dataset lexicon`.

### Run the Optional Pipeline

```powershell
python .\scripts\download_data.py --max-ddd-shards 8 --allow-gated-skip
python .\scripts\prepare_data.py
```

Outputs are written to `data/processed/`:
- `sentences.csv`
- `vocabulary.csv`
- `exercises.json`
- `data_quality_report.json` and `data_quality_report.md`

---

## 3. Text Cleaning and Difficulty Rules

1. **Unicode Cleanup**: Normalizes Khmer text to NFC and cleans extra spaces while keeping all Khmer vowels, subscript coengs (`្`), and diacritics.
2. **Bad Text Removal**: Drops empty rows, links/HTML, broken coeng sequences, and rows without enough Khmer characters (`< 65%` for sentences, `< 80%` for vocabulary).
3. **Length Limits**:
   - Sentences: `8` to `180` visible characters.
   - Vocabulary: up to `40` visible characters, `1–3` words, no sentence-ending punctuation.
4. **Duplicate Removal**: Removes exact duplicate texts automatically.
5. **Difficulty Levels**:
   - **Sentences**: Beginner (`<= 50` chars, `<= 7` coengs), Intermediate (`<= 95` chars, `<= 15` coengs), Advanced (above that).
   - **Vocabulary**: Beginner (`<= 10` chars, `<= 2` coengs, no spaces, 1–2 syllables), Intermediate (`<= 22` chars, `<= 5` coengs), Advanced (above that).
6. **Review Status**: Imported raw records start as `pending_review` until reviewed.

### Run Data Tests

```powershell
Set-Location .\scripts
pytest
```

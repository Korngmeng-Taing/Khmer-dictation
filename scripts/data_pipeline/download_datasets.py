"""Dataset downloaders for DDD Khmer Speech and Khmer Lexicon."""

import logging
import time
from pathlib import Path
from typing import Any

import fsspec
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import requests
from huggingface_hub import hf_hub_download, hf_hub_url

from data_pipeline.config import (
    DDD_ATTRIBUTION,
    DDD_DATASET_ID,
    DDD_LICENSE,
    DDD_TEXT_COLUMNS,
    LEXICON_ATTRIBUTION,
    LEXICON_DATASET_ID,
    LEXICON_LICENSE,
    RAW_DDD_DIR,
    RAW_LEXICON_DIR,
    get_hf_token,
)
from data_pipeline.schema_inspector import (
    GatedDatasetError,
    inspect_hf_dataset_repo,
    inspect_parquet_file,
    inspect_tabular_file,
    save_schema_report,
)

logger = logging.getLogger(__name__)
DATASETS_SERVER_BASE = "https://datasets-server.huggingface.co"


def _write_attribution_file(
    target_dir: Path, dataset_id: str, license_name: str, attribution: str, notes: str
) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    content = (
        f"# Dataset Attribution\n\n"
        f"- **Dataset**: `{dataset_id}`\n"
        f"- **URL**: https://huggingface.co/datasets/{dataset_id}\n"
        f"- **License**: `{license_name}`\n"
        f"- **Required Attribution**: {attribution}\n\n"
        f"## Usage Notes\n\n{notes}\n"
    )
    (target_dir / "ATTRIBUTION.md").write_text(content, encoding="utf-8")


def download_ddd_dataset(
    output_dir: Path = RAW_DDD_DIR,
    max_rows: int = 6000,
    max_shards: int = 4,
    mode: str = "parquet",
    token: str | None = None,
) -> dict[str, Any]:
    """Download non-audio transcript and metadata rows from DDD Khmer Speech.

    Default mode ('parquet') reads strided Parquet shards via HTTP range requests
    and column projection (cache_type='none') so embedded 16 kHz original audio
    bytes are skipped. Mode 'datasets_server' queries the HF Datasets Server API
    with rate-limit backoff.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    effective_token = token if token is not None else get_hf_token()
    headers = {"Authorization": f"Bearer {effective_token}"} if effective_token else {}

    if mode == "datasets_server":
        return _download_ddd_via_datasets_server(
            output_dir=output_dir, max_rows=max_rows, headers=headers
        )

    repo_meta = inspect_hf_dataset_repo(DDD_DATASET_ID, token=effective_token)
    parquet_files = sorted(
        f["rfilename"]
        for f in repo_meta["files"]
        if f["rfilename"].startswith("data/") and f["rfilename"].endswith(".parquet")
    )
    if not parquet_files:
        raise RuntimeError(f"No Parquet shards found in {DDD_DATASET_ID}")

    if max_shards > 0 and max_shards < len(parquet_files):
        # Stride evenly across all 34 shards for diverse topics and speakers
        indices = sorted(
            {
                round(i * (len(parquet_files) - 1) / max(1, max_shards - 1))
                for i in range(max_shards)
            }
        )
        selected_shards = [parquet_files[i] for i in indices]
    else:
        selected_shards = parquet_files

    logger.info(
        "Reading %d/%d strided DDD Parquet shards (text/metadata columns only)...",
        len(selected_shards),
        len(parquet_files),
    )

    fs = fsspec.filesystem("https", headers=headers)
    tables: list[pa.Table] = []
    inspected_remote_schema: list[dict[str, str]] | None = None

    for shard_path in selected_shards:
        url = hf_hub_url(
            repo_id=DDD_DATASET_ID,
            filename=shard_path,
            repo_type="dataset",
        )
        with fs.open(url, "rb", block_size=65536, cache_type="none") as remote_file:
            pf = pq.ParquetFile(remote_file)
            arrow_schema = pf.schema_arrow
            if inspected_remote_schema is None:
                inspected_remote_schema = [
                    {"name": field.name, "type": str(field.type)}
                    for field in arrow_schema
                ]
            available_cols = [c for c in DDD_TEXT_COLUMNS if c in arrow_schema.names]
            if not available_cols:
                raise RuntimeError(
                    f"Expected text columns not found in shard {shard_path}. "
                    f"Available: {arrow_schema.names}"
                )
            table = pf.read(columns=available_cols)
            tables.append(table)
            logger.info("Read %d rows from %s", table.num_rows, shard_path)

    combined = pa.concat_tables(tables)
    raw_output_path = output_dir / "ddd_raw.parquet"
    pq.write_table(combined, raw_output_path)

    local_schema = inspect_parquet_file(raw_output_path)
    local_schema["remote_full_columns"] = inspected_remote_schema or []
    local_schema["selected_shards"] = selected_shards
    local_schema["total_shards_available"] = len(parquet_files)
    save_schema_report(local_schema, output_dir / "schema.json")

    _write_attribution_file(
        output_dir,
        dataset_id=DDD_DATASET_ID,
        license_name=DDD_LICENSE,
        attribution=DDD_ATTRIBUTION,
        notes=(
            "Only transcript and metadata columns were extracted via Parquet column "
            "projection. Original DDD audio was intentionally excluded and is never "
            "used for TTS training or playback."
        ),
    )
    return {
        "raw_file": str(raw_output_path),
        "rows_downloaded": combined.num_rows,
        "shards_downloaded": len(selected_shards),
        "schema_file": str(output_dir / "schema.json"),
    }


def _download_ddd_via_datasets_server(
    output_dir: Path,
    max_rows: int,
    headers: dict[str, str],
) -> dict[str, Any]:
    session = requests.Session()
    session.headers.update(headers)

    info_resp = session.get(
        f"{DATASETS_SERVER_BASE}/info",
        params={"dataset": DDD_DATASET_ID, "config": "default"},
        timeout=30,
    )
    info_resp.raise_for_status()
    info_json = info_resp.json()["dataset_info"]
    total_rows = int(info_json["splits"]["train"]["num_examples"])
    remote_features = info_json["features"]

    page_size = 100
    target_rows = min(max_rows, total_rows) if max_rows > 0 else total_rows
    num_pages = max(1, (target_rows + page_size - 1) // page_size)
    max_offset = max(0, total_rows - page_size)
    if num_pages == 1:
        offsets = [0]
    else:
        step = max(page_size, max_offset // max(1, num_pages - 1))
        offsets = list(range(0, max_offset + 1, step))[:num_pages]

    logger.info(
        "Inspecting DDD (%d total rows); fetching %d strided pages (~%d rows, text/metadata only)...",
        total_rows,
        len(offsets),
        len(offsets) * page_size,
    )

    records: list[dict[str, Any]] = []
    for i, offset in enumerate(offsets, 1):
        resp = None
        for attempt in range(5):
            resp = session.get(
                f"{DATASETS_SERVER_BASE}/rows",
                params={
                    "dataset": DDD_DATASET_ID,
                    "config": "default",
                    "split": "train",
                    "offset": offset,
                    "length": page_size,
                },
                timeout=30,
            )
            if resp.status_code != 429:
                break
            wait_s = int(resp.headers.get("Retry-After", 2 ** (attempt + 1)))
            logger.warning("Rate-limited (429); waiting %ds before retry...", wait_s)
            time.sleep(wait_s)
        assert resp is not None
        resp.raise_for_status()
        for item in resp.json().get("rows", []):
            row_data = item["row"]
            records.append({col: row_data.get(col) for col in DDD_TEXT_COLUMNS})
        if i % 15 == 0 or i == len(offsets):
            logger.info("Fetched %d/%d pages (%d rows)", i, len(offsets), len(records))

    df = pd.DataFrame(records)
    raw_output_path = output_dir / "ddd_raw.parquet"
    df.to_parquet(raw_output_path, index=False)

    local_schema = inspect_parquet_file(raw_output_path)
    local_schema["remote_full_features"] = remote_features
    local_schema["remote_total_rows"] = total_rows
    local_schema["sampled_offsets"] = offsets
    save_schema_report(local_schema, output_dir / "schema.json")

    _write_attribution_file(
        output_dir,
        dataset_id=DDD_DATASET_ID,
        license_name=DDD_LICENSE,
        attribution=DDD_ATTRIBUTION,
        notes=(
            "Transcript and metadata columns were retrieved from the Hugging Face "
            "Datasets Server across strided offsets. The 'audio' field was excluded "
            "and original DDD audio is never downloaded or used for TTS training."
        ),
    )
    return {
        "raw_file": str(raw_output_path),
        "rows_downloaded": len(df),
        "remote_total_rows": total_rows,
        "schema_file": str(output_dir / "schema.json"),
    }


def download_lexicon_dataset(
    output_dir: Path = RAW_LEXICON_DIR,
    token: str | None = None,
) -> dict[str, Any]:
    """Download raw data files for khopilot/khmer-lexicon using sanctioned HF auth."""
    effective_token = token if token is not None else get_hf_token()
    if not effective_token:
        raise GatedDatasetError(
            f"Dataset '{LEXICON_DATASET_ID}' is gated and requires HF_TOKEN. "
            f"Request access at https://huggingface.co/datasets/{LEXICON_DATASET_ID}, "
            f"set HF_TOKEN in .env, and re-run."
        )

    repo_meta = inspect_hf_dataset_repo(LEXICON_DATASET_ID, token=effective_token)
    data_files = [
        f["rfilename"]
        for f in repo_meta["files"]
        if f["rfilename"].lower().endswith((".parquet", ".csv", ".jsonl", ".json"))
        and not f["rfilename"].startswith(".")
    ]
    if not data_files:
        raise RuntimeError(
            f"No tabular data files found in '{LEXICON_DATASET_ID}': {repo_meta['files']}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    downloaded_paths: list[Path] = []
    schemas: list[dict[str, Any]] = []

    for filename in data_files:
        local_path = Path(
            hf_hub_download(
                repo_id=LEXICON_DATASET_ID,
                filename=filename,
                repo_type="dataset",
                token=effective_token,
                local_dir=output_dir,
            )
        )
        downloaded_paths.append(local_path)
        schemas.append(inspect_tabular_file(local_path))

    save_schema_report(
        {"dataset_id": LEXICON_DATASET_ID, "files": schemas},
        output_dir / "schema.json",
    )
    _write_attribution_file(
        output_dir,
        dataset_id=LEXICON_DATASET_ID,
        license_name=LEXICON_LICENSE,
        attribution=LEXICON_ATTRIBUTION,
        notes=(
            "Entries require educational suitability review before activation. "
            "Original raw files are preserved unmodified."
        ),
    )
    return {
        "files": [str(p) for p in downloaded_paths],
        "schema_file": str(output_dir / "schema.json"),
    }

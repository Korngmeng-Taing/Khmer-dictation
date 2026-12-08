"""Runtime schema inspection utilities for raw datasets."""

import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq
from huggingface_hub import HfApi
from huggingface_hub.errors import GatedRepoError, HfHubHTTPError

logger = logging.getLogger(__name__)


class GatedDatasetError(RuntimeError):
    """Raised when a gated Hugging Face dataset cannot be accessed without approval."""


def inspect_parquet_file(path: Path) -> dict[str, Any]:
    """Inspect a local Parquet file and return its schema and row count."""
    parquet_file = pq.ParquetFile(path)
    schema = parquet_file.schema_arrow
    columns = [
        {
            "name": field.name,
            "type": str(field.type),
            "nullable": field.nullable,
        }
        for field in schema
    ]
    return {
        "file": str(path),
        "format": "parquet",
        "num_rows": parquet_file.metadata.num_rows,
        "num_row_groups": parquet_file.metadata.num_row_groups,
        "columns": columns,
    }


def inspect_tabular_file(path: Path) -> dict[str, Any]:
    """Inspect a local Parquet, CSV, or JSONL dataset file."""
    suffix = path.suffix.lower()
    if suffix == ".parquet":
        return inspect_parquet_file(path)
    if suffix == ".csv":
        df = pd.read_csv(path, nrows=100)
        total_rows = sum(1 for _ in path.open("r", encoding="utf-8")) - 1
        return {
            "file": str(path),
            "format": "csv",
            "num_rows": max(0, total_rows),
            "columns": [
                {"name": col, "type": str(dtype), "nullable": True}
                for col, dtype in df.dtypes.items()
            ],
        }
    if suffix in (".jsonl", ".json"):
        df = pd.read_json(path, lines=(suffix == ".jsonl"))
        return {
            "file": str(path),
            "format": suffix.lstrip("."),
            "num_rows": len(df),
            "columns": [
                {"name": col, "type": str(dtype), "nullable": True}
                for col, dtype in df.dtypes.items()
            ],
        }
    raise ValueError(f"Unsupported dataset file format: {path}")


def inspect_hf_dataset_repo(
    dataset_id: str, token: str | None = None
) -> dict[str, Any]:
    """Inspect Hugging Face dataset repository metadata and available data files."""
    api = HfApi(token=token)
    try:
        info = api.dataset_info(dataset_id, files_metadata=True)
    except GatedRepoError as exc:
        raise GatedDatasetError(
            f"Dataset '{dataset_id}' is gated. Accept the dataset terms on "
            f"https://huggingface.co/datasets/{dataset_id} and set HF_TOKEN in .env."
        ) from exc
    except HfHubHTTPError as exc:
        status_code = getattr(exc.response, "status_code", None)
        if status_code in (401, 403):
            raise GatedDatasetError(
                f"Access denied ({status_code}) for '{dataset_id}'. "
                f"Ensure HF_TOKEN is valid and terms are accepted on Hugging Face."
            ) from exc
        raise

    siblings = [
        {"rfilename": s.rfilename, "size": s.size}
        for s in (info.siblings or [])
    ]
    return {
        "dataset_id": dataset_id,
        "gated": bool(getattr(info, "gated", False)),
        "card_data": info.card_data.to_dict() if info.card_data else {},
        "files": siblings,
    }


def save_schema_report(schema_data: dict[str, Any], output_path: Path) -> Path:
    """Write an inspected schema dictionary to disk as formatted JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(schema_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Saved schema report to %s", output_path)
    return output_path

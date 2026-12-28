"""Discovery and labeling for available Khmer TTS models."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TTSModelInfo:
    id: str
    label: str
    backend: str
    is_default: bool = False


def _is_mms_vits_dir(path: Path) -> bool:
    config_file = path / "config.json"
    if not path.is_dir() or not config_file.is_file():
        return False
    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))
    except Exception:
        return False
    archs = data.get("architectures") or []
    return data.get("model_type") == "vits" or "VitsModel" in archs


def format_model_label(model_id: str | None) -> str:
    resolved = model_id or "openbmb/VoxCPM2"
    if resolved == "openbmb/VoxCPM2":
        return "VoxCPM2 (Default)"
    if resolved == "mms-khm-6753-v6-checkpoint-800":
        return "MMS Fine-Tune"
    if resolved.startswith("mms"):
        return f"MMS Fine-Tune ({resolved})"
    return resolved


def discover_tts_models(
    models_dir: Path,
    default_model_id: str = "openbmb/VoxCPM2",
) -> list[TTSModelInfo]:
    """Return configured VoxCPM2 model plus any local VITS folders in models_dir."""
    models: list[TTSModelInfo] = [
        TTSModelInfo(
            id=default_model_id,
            label=format_model_label(default_model_id),
            backend="voxcpm2",
            is_default=True,
        )
    ]
    if models_dir.is_dir():
        for entry in sorted(models_dir.iterdir(), key=lambda p: p.name.lower()):
            if entry.name == default_model_id:
                continue
            if _is_mms_vits_dir(entry):
                models.append(
                    TTSModelInfo(
                        id=entry.name,
                        label=format_model_label(entry.name),
                        backend="mms",
                        is_default=False,
                    )
                )
    return models

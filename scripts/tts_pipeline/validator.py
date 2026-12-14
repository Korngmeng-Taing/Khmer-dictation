"""Audio file validation checks for generated Khmer TTS WAV files."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf


@dataclass
class AudioValidationResult:
    """Validation result for a single generated audio file."""

    exercise_id: str
    file_path: str
    is_valid: bool
    duration: float
    sample_rate: int
    rms_energy: float
    peak_amplitude: float
    issues: list[str]
    warnings: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "exercise_id": self.exercise_id,
            "file_path": self.file_path,
            "is_valid": self.is_valid,
            "duration": self.duration,
            "sample_rate": self.sample_rate,
            "rms_energy": self.rms_energy,
            "peak_amplitude": self.peak_amplitude,
            "issues": self.issues,
            "warnings": self.warnings or [],
        }


def _leading_silence_s(arr: np.ndarray, sample_rate: int, threshold: float = 0.005) -> float:
    if arr.size == 0 or sample_rate <= 0:
        return 0.0
    idx = np.where(np.abs(arr) > threshold)[0]
    if idx.size == 0:
        return float(arr.size / sample_rate)
    return float(idx[0] / sample_rate)


def _trailing_silence_s(arr: np.ndarray, sample_rate: int, threshold: float = 0.005) -> float:
    if arr.size == 0 or sample_rate <= 0:
        return 0.0
    idx = np.where(np.abs(arr) > threshold)[0]
    if idx.size == 0:
        return float(arr.size / sample_rate)
    return float((arr.size - 1 - idx[-1]) / sample_rate)


def validate_audio_file(
    wav_path: Path,
    exercise_id: str | None = None,
    min_duration_s: float = 0.2,
    max_duration_s: float = 60.0,
    min_sample_rate: int = 16000,
    min_rms: float = 1e-4,
    min_peak: float = 0.005,
    max_leading_silence_s: float = 2.0,
    max_trailing_silence_s: float = 2.5,
) -> AudioValidationResult:
    """Validate existence, readability, duration, sample rate, and signal quality."""
    ex_id = exercise_id or wav_path.stem
    issues: list[str] = []
    warnings: list[str] = []

    if not wav_path.exists():
        return AudioValidationResult(
            exercise_id=ex_id,
            file_path=str(wav_path),
            is_valid=False,
            duration=0.0,
            sample_rate=0,
            rms_energy=0.0,
            peak_amplitude=0.0,
            issues=["file_missing"],
            warnings=warnings,
        )

    if wav_path.stat().st_size <= 44:
        return AudioValidationResult(
            exercise_id=ex_id,
            file_path=str(wav_path),
            is_valid=False,
            duration=0.0,
            sample_rate=0,
            rms_energy=0.0,
            peak_amplitude=0.0,
            issues=["file_empty_or_header_only"],
            warnings=warnings,
        )

    try:
        samples, sample_rate = sf.read(str(wav_path), dtype="float32", always_2d=False)
    except Exception as exc:
        return AudioValidationResult(
            exercise_id=ex_id,
            file_path=str(wav_path),
            is_valid=False,
            duration=0.0,
            sample_rate=0,
            rms_energy=0.0,
            peak_amplitude=0.0,
            issues=[f"unreadable_audio: {exc}"],
            warnings=warnings,
        )

    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim > 1:
        arr = arr.mean(axis=-1)

    if arr.size == 0:
        issues.append("empty_waveform")
        return AudioValidationResult(
            exercise_id=ex_id,
            file_path=str(wav_path),
            is_valid=False,
            duration=0.0,
            sample_rate=int(sample_rate),
            rms_energy=0.0,
            peak_amplitude=0.0,
            issues=issues,
            warnings=warnings,
        )

    if not np.isfinite(arr).all():
        issues.append("non_finite_samples")

    duration = float(len(arr) / sample_rate) if sample_rate > 0 else 0.0
    if sample_rate < min_sample_rate:
        issues.append(f"low_sample_rate:{sample_rate}")
    if duration < min_duration_s:
        issues.append(f"too_short:{duration:.3f}s")
    if duration > max_duration_s:
        issues.append(f"too_long:{duration:.3f}s")

    rms = float(np.sqrt(np.mean(np.square(arr)))) if arr.size else 0.0
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    if rms < min_rms:
        issues.append(f"near_silent_rms:{rms:.6f}")
    if peak < min_peak:
        issues.append(f"near_silent_peak:{peak:.6f}")

    leading_silence = _leading_silence_s(arr, int(sample_rate))
    trailing_silence = _trailing_silence_s(arr, int(sample_rate))
    if leading_silence > max_leading_silence_s:
        warnings.append(f"long_leading_silence:{leading_silence:.3f}s")
    if trailing_silence > max_trailing_silence_s:
        warnings.append(f"long_trailing_silence:{trailing_silence:.3f}s")
    if peak > 0.99:
        warnings.append(f"near_clipping_peak:{peak:.6f}")

    return AudioValidationResult(
        exercise_id=ex_id,
        file_path=str(wav_path),
        is_valid=len(issues) == 0,
        duration=round(duration, 3),
        sample_rate=int(sample_rate),
        rms_energy=round(rms, 6),
        peak_amplitude=round(peak, 6),
        issues=issues,
        warnings=warnings,
    )


def validate_audio_directory(audio_dir: Path) -> dict[str, Any]:
    """Validate all .wav files inside audio_dir and return summary + per-file report."""
    wav_files = sorted(audio_dir.glob("*.wav"))
    results = [validate_audio_file(p) for p in wav_files]
    valid_count = sum(1 for r in results if r.is_valid)
    invalid_count = len(results) - valid_count
    warning_count = sum(len(r.warnings or []) for r in results)

    report = {
        "audio_dir": str(audio_dir),
        "total_files": len(results),
        "valid_files": valid_count,
        "invalid_files": invalid_count,
        "warning_count": warning_count,
        "results": [r.to_dict() for r in results],
    }
    report_path = audio_dir / "validation_report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report

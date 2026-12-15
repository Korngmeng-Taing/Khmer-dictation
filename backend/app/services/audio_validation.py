"""In-process WAV inspection for admin audio diagnostics.

The backend image intentionally does not ship ``soundfile``/libsndfile, so this
module uses the standard-library ``wave`` parser plus NumPy. It only accepts
uncompressed PCM WAV, which is what the VoxCPM2 worker writes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import io
import wave

import numpy as np


@dataclass
class WavAnalysis:
    is_valid: bool
    duration: float = 0.0
    sample_rate: int = 0
    channels: int = 0
    sample_width: int = 0
    frame_count: int = 0
    peak_amplitude: float = 0.0
    rms_energy: float = 0.0
    is_silent: bool = True
    issues: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "valid" if self.is_valid else "invalid"


def analyze_wav_bytes(data: bytes) -> WavAnalysis:
    """Parse PCM WAV bytes and report real duration/level/validity values."""
    issues: list[str] = []
    if not data:
        return WavAnalysis(is_valid=False, issues=["empty_file"])
    if len(data) <= 44:
        return WavAnalysis(is_valid=False, issues=["file_empty_or_header_only"])
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return WavAnalysis(is_valid=False, issues=["not_a_wav_file"])

    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            channels = wav.getnchannels()
            sample_width = wav.getsampwidth()
            sample_rate = wav.getframerate()
            frame_count = wav.getnframes()
            compression = wav.getcomptype()
            raw = wav.readframes(frame_count)
    except (wave.Error, EOFError) as exc:
        return WavAnalysis(is_valid=False, issues=[f"unreadable_audio: {exc}"])

    if compression != "NONE":
        return WavAnalysis(
            is_valid=False,
            sample_rate=sample_rate,
            channels=channels,
            sample_width=sample_width,
            issues=[f"unsupported_compression:{compression}"],
        )

    dtype_map = {1: np.uint8, 2: np.int16, 4: np.int32}
    dtype = dtype_map.get(sample_width)
    if dtype is None:
        return WavAnalysis(
            is_valid=False,
            sample_rate=sample_rate,
            channels=channels,
            sample_width=sample_width,
            issues=[f"unsupported_sample_width:{sample_width}"],
        )

    samples = np.frombuffer(raw, dtype=dtype).astype(np.float32)
    if sample_width == 1:
        samples = (samples - 128.0) / 128.0
    elif sample_width == 2:
        samples /= 32768.0
    else:
        samples /= 2147483648.0

    if channels > 1:
        usable = (samples.size // channels) * channels
        samples = samples[:usable].reshape(-1, channels).mean(axis=1)

    if samples.size == 0:
        return WavAnalysis(
            is_valid=False,
            sample_rate=sample_rate,
            channels=channels,
            sample_width=sample_width,
            issues=["empty_waveform"],
        )

    if not np.isfinite(samples).all():
        issues.append("non_finite_samples")

    duration = float(samples.size / sample_rate) if sample_rate > 0 else 0.0
    peak = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(np.square(samples))))
    is_silent = peak < 0.005 or rms < 1e-4

    if sample_rate < 16000:
        issues.append(f"low_sample_rate:{sample_rate}")
    if duration < 0.2:
        issues.append(f"too_short:{duration:.3f}s")
    if rms < 1e-4:
        issues.append(f"near_silent_rms:{rms:.6f}")
    if peak < 0.005:
        issues.append(f"near_silent_peak:{peak:.6f}")

    return WavAnalysis(
        is_valid=len(issues) == 0,
        duration=round(duration, 3),
        sample_rate=int(sample_rate),
        channels=int(channels),
        sample_width=int(sample_width),
        frame_count=int(frame_count),
        peak_amplitude=round(peak, 6),
        rms_energy=round(rms, 6),
        is_silent=is_silent,
        issues=issues,
    )

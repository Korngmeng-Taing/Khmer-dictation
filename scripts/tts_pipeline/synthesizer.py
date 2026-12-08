"""VoxPocket-TTS-Khmer wrapper, text chunking, and batch audio generation."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import soundfile as sf

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISES_JSON = PROJECT_ROOT / "data" / "processed" / "exercises.json"
DEFAULT_AUDIO_DIR = PROJECT_ROOT / "audio" / "generated"
DEFAULT_MODEL_ID = "muyleanging/VoxPocket-TTS-Khmer"
DEFAULT_VOICE_DESIGN = "A young woman, clear and bright voice, cheerful tone"
MAX_PART_CHARS = 110
PAUSE_SECONDS = 0.18

KH_DIGITS = str.maketrans("០១២៣៤៥៦៧៨៩", "0123456789")
KH_SYLLABLE_RE = re.compile(r"[ក-ឳ](?:្[ក-ឳ]|[ា-៑៓៝])*")


class TTSBackend(Protocol):
    """Protocol abstracting the VoxCPM TTS model for testing and inference."""

    sample_rate: int

    def synthesize_chunk(self, text: str, seed: int) -> np.ndarray:
        """Synthesize a single short text chunk into a 1D float32 numpy waveform."""


class VoxPocketBackend:
    """Pretrained muyleanging/VoxPocket-TTS-Khmer inference backend via voxcpm."""

    def __init__(
        self,
        model_id: str = DEFAULT_MODEL_ID,
        device: str = "auto",
        cfg_value: float = 2.0,
        inference_timesteps: int = 10,
        voice_design: str = DEFAULT_VOICE_DESIGN,
    ) -> None:
        import torch
        from voxcpm.core import VoxCPM

        if device == "auto":
            resolved_device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            resolved_device = device

        self.device = resolved_device
        self.cfg_value = cfg_value
        self.inference_timesteps = inference_timesteps
        self.voice_design = voice_design.strip()
        self._torch = torch

        logger.info(
            "Loading pretrained TTS model '%s' on device='%s'...",
            model_id,
            resolved_device,
        )
        self._model = VoxCPM.from_pretrained(
            hf_model_id=model_id,
            load_denoiser=False,
            optimize=False,
            device=resolved_device,
        )
        self.sample_rate = int(self._model.tts_model.sample_rate)
        logger.info("Loaded VoxPocket model (sample_rate=%d Hz)", self.sample_rate)

    def synthesize_chunk(self, text: str, seed: int) -> np.ndarray:
        """Generate waveform for one short Khmer segment using designed voice prompt."""
        self._torch.manual_seed(seed)
        if self.device == "cuda" and self._torch.cuda.is_available():
            self._torch.cuda.manual_seed_all(seed)

        prompt_text = f"({self.voice_design}){text}" if self.voice_design else text
        wav = self._model.generate(
            text=prompt_text,
            cfg_value=float(self.cfg_value),
            inference_timesteps=int(self.inference_timesteps),
        )
        arr = np.asarray(wav, dtype=np.float32).squeeze()
        if arr.ndim > 1:
            arr = arr.mean(axis=-1)
        return arr


def prepare_tts_text(reference_text: str) -> list[str]:
    """Prepare Khmer reference text for VoxPocket TTS without mutating stored text.

    Applies NFC normalization, strips zero-width spaces, expands Khmer repetition
    sign (ៗ) conservatively, and splits long sentences into <= MAX_PART_CHARS chunks.
    """
    text = unicodedata.normalize("NFC", reference_text).replace("\u200B", "").strip()
    if not text:
        return []

    # Expand Khmer and Arabic numerals to Khmer words before synthesis
    text = text.translate(KH_DIGITS)
    ones = ["សូន្យ", "មួយ", "ពីរ", "បី", "បួន", "ប្រាំ", "ប្រាំមួយ", "ប្រាំពីរ", "ប្រាំបី", "ប្រាំបួន"]
    tens = ["", "ដប់", "ម្ភៃ", "សាមសិប", "សែសិប", "ហាសិប", "ហុកសិប", "ចិតសិប", "ប៉ែតសិប", "កៅសិប"]

    def _under_1000(n: int) -> str:
        h, r = divmod(n, 100)
        t, o = divmod(r, 10)
        return (ones[h] + "រយ" if h else "") + tens[t] + (ones[o] if o else "")

    def _num_to_khmer(n: int) -> str:
        if n == 0:
            return ones[0]
        if n >= 1_000_000:
            q, r = divmod(n, 1_000_000)
            return _num_to_khmer(q) + "លាន" + (_num_to_khmer(r) if r else "")
        sen, r = divmod(n, 100_000)
        mern, r = divmod(r, 10_000)
        poan, r = divmod(r, 1000)
        out = ""
        for c, u in ((sen, "សែន"), (mern, "ម៉ឺន"), (poan, "ពាន់")):
            if c:
                out += ones[c] + u
        return out + (_under_1000(r) if r else "")

    text = re.sub(r"(?<!\d)\d+(?!\d)", lambda m: _num_to_khmer(int(m.group(0))), text)

    # Expand repetition mark ៗ -> repeat previous syllable/word when present
    if "ៗ" in text:
        try:
            from khmernltk import word_tokenize

            tokens = word_tokenize(text)
            expanded: list[str] = []
            prev_word = ""
            for tok in tokens:
                if "ៗ" in tok:
                    for idx, seg in enumerate(tok.split("ៗ")):
                        if idx > 0 and prev_word:
                            expanded.append(prev_word)
                        if seg:
                            expanded.append(seg)
                            if seg.strip():
                                prev_word = seg
                else:
                    expanded.append(tok)
                    if tok.strip():
                        prev_word = tok
            text = "".join(expanded)
        except ImportError:
            text = re.sub(
                r"(\S*?)\s*ៗ",
                lambda m: m[1] + (KH_SYLLABLE_RE.findall(m[1]) or [""])[-1],
                text,
            )

    # Collapse whitespace between Khmer letters as recommended by VoxPocket demo
    text = re.sub(r"(?<=[\u1780-\u17FF])\s+(?=[\u1780-\u17FF])", "", text)
    text = re.sub(r"\s+", " ", text).strip()

    if len(text) <= MAX_PART_CHARS:
        return [text]

    # Split at sentence boundaries first, then spaces/clause boundaries if needed
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[។៕?!])\s*", text)
        if s.strip()
    ]
    chunks: list[str] = []
    for sent in sentences:
        if len(sent) <= MAX_PART_CHARS:
            chunks.append(sent)
            continue
        words = sent.split(" ")
        current = ""
        for word in words:
            if len(word) > MAX_PART_CHARS:
                if current:
                    chunks.append(current)
                    current = ""
                for start in range(0, len(word), MAX_PART_CHARS):
                    chunks.append(word[start : start + MAX_PART_CHARS])
            elif current and len(current) + 1 + len(word) > MAX_PART_CHARS:
                chunks.append(current)
                current = word
            else:
                current = f"{current} {word}" if current else word
        if current:
            chunks.append(current)
    return chunks or [text]


def synthesize_text(
    backend: TTSBackend,
    reference_text: str,
    seed: int = 42,
) -> tuple[np.ndarray, int]:
    """Synthesize full exercise text by concatenating chunk waveforms."""
    parts = prepare_tts_text(reference_text)
    if not parts:
        raise ValueError("Cannot synthesize empty text")

    sr = backend.sample_rate
    gap = np.zeros(int(PAUSE_SECONDS * sr), dtype=np.float32)
    pieces: list[np.ndarray] = []

    for idx, part in enumerate(parts):
        wav = backend.synthesize_chunk(part, seed=seed + idx)
        pieces.append(wav)
        if idx < len(parts) - 1:
            pieces.append(gap)

    combined = np.concatenate(pieces) if len(pieces) > 1 else pieces[0]
    return combined, sr


def text_sha256(text: str) -> str:
    """Return SHA-256 hex digest of UTF-8 reference text for deduplication."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class AudioGenerationRecord:
    """Metadata record persisted per generated audio file."""

    exercise_id: str
    file_path: str
    file_format: str
    duration: float
    sample_rate: int
    generation_status: str
    generated_at: str
    text_sha256: str
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "exercise_id": self.exercise_id,
            "file_path": self.file_path,
            "file_format": self.file_format,
            "duration": self.duration,
            "sample_rate": self.sample_rate,
            "generation_status": self.generation_status,
            "generated_at": self.generated_at,
            "text_sha256": self.text_sha256,
            "error": self.error,
        }


def load_manifest(manifest_path: Path) -> dict[str, dict[str, Any]]:
    """Load existing audio generation manifest keyed by exercise_id."""
    if not manifest_path.exists():
        return {}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {item["exercise_id"]: item for item in data if "exercise_id" in item}
    if isinstance(data, dict) and "items" in data:
        return {item["exercise_id"]: item for item in data["items"]}
    return {}


def save_manifest(manifest_path: Path, records: dict[str, dict[str, Any]]) -> Path:
    """Write audio generation manifest JSON safely."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "model_id": DEFAULT_MODEL_ID,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_records": len(records),
        "items": list(records.values()),
    }
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest_path


def generate_batch_audio(
    exercises: list[dict[str, Any]],
    backend: TTSBackend,
    audio_dir: Path = DEFAULT_AUDIO_DIR,
    force: bool = False,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate WAV files for approved/selected exercises, skipping unchanged ones."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = audio_dir / "manifest.json"
    manifest = load_manifest(manifest_path)

    counts = {"generated": 0, "skipped_existing": 0, "failed": 0}

    for idx, ex in enumerate(exercises):
        ex_id = str(ex["exercise_id"])
        ref_text = str(ex["reference_text"])
        digest = text_sha256(ref_text)
        wav_path = audio_dir / f"{ex_id}.wav"
        rel_path = f"audio/generated/{ex_id}.wav"

        existing = manifest.get(ex_id)
        if (
            not force
            and existing
            and existing.get("generation_status") in ("generated", "skipped_existing")
            and existing.get("text_sha256") == digest
            and wav_path.exists()
            and wav_path.stat().st_size > 44
        ):
            counts["skipped_existing"] += 1
            continue

        try:
            audio_arr, sr = synthesize_text(backend, ref_text, seed=seed + idx)
            if audio_arr.size == 0 or not np.isfinite(audio_arr).all():
                raise ValueError("Synthesized waveform is empty or contains NaN/Inf")

            sf.write(str(wav_path), audio_arr, sr, subtype="PCM_16")
            duration = round(float(len(audio_arr) / sr), 3)

            record = AudioGenerationRecord(
                exercise_id=ex_id,
                file_path=rel_path,
                file_format="wav",
                duration=duration,
                sample_rate=sr,
                generation_status="generated",
                generated_at=datetime.now(timezone.utc).isoformat(),
                text_sha256=digest,
            )
            manifest[ex_id] = record.to_dict()
            counts["generated"] += 1
            logger.info("Generated %s (%.2fs @ %d Hz)", rel_path, duration, sr)
        except Exception as exc:
            logger.exception("TTS generation failed for %s: %s", ex_id, exc)
            record = AudioGenerationRecord(
                exercise_id=ex_id,
                file_path=rel_path,
                file_format="wav",
                duration=0.0,
                sample_rate=0,
                generation_status="failed",
                generated_at=datetime.now(timezone.utc).isoformat(),
                text_sha256=digest,
                error=str(exc),
            )
            manifest[ex_id] = record.to_dict()
            counts["failed"] += 1

        save_manifest(manifest_path, manifest)

    save_manifest(manifest_path, manifest)
    return {
        "manifest_path": str(manifest_path),
        "counts": counts,
    }

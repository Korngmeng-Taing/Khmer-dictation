"""openbmb/VoxCPM2 wrapper, text chunking, and batch audio generation."""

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

from .validator import validate_audio_file

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXERCISES_JSON = PROJECT_ROOT / "data" / "processed" / "exercises.json"
DEFAULT_AUDIO_DIR = PROJECT_ROOT / "audio" / "generated"
DEFAULT_MODEL_ID = "openbmb/VoxCPM2"
DEFAULT_VOICE_SOURCE = "woman-2"
CURATED_VOICE_REPO = "muyleanging/VoxPocket-TTS-Demo"
CURATED_VOICES = ("woman-1", "woman-2", "man-1")
MAX_PART_CHARS = 110
PAUSE_SECONDS = 0.18
VOCAB_REPEAT_PAUSE_SECONDS = 0.45
EDGE_PAD_SECONDS = 0.35
DEFAULT_STEPS = 12
DEFAULT_CFG_VALUE = 2.0
VOCAB_CFG_VALUE = 2.2
PEAK_TARGET = 0.85

KH_DIGITS = str.maketrans("០១២៣៤៥៦៧៨៩", "0123456789")
KH_SYLLABLE_RE = re.compile(r"[ក-ឳ](?:្[ក-ឳ]|[ា-៑៓៝])*")
KH_DIGIT_WORDS = {
    "0": "សូន្យ",
    "1": "មួយ",
    "2": "ពីរ",
    "3": "បី",
    "4": "បួន",
    "5": "ប្រាំ",
    "6": "ប្រាំមួយ",
    "7": "ប្រាំពីរ",
    "8": "ប្រាំបី",
    "9": "ប្រាំបួន",
}
KH_TENS = ["", "ដប់", "ម្ភៃ", "សាមសិប", "សែសិប", "ហាសិប", "ហុកសិប", "ចិតសិប", "ប៉ែតសិប", "កៅសិប"]


class TTSBackend(Protocol):
    """Protocol abstracting the TTS model for testing and inference."""

    sample_rate: int

    def synthesize_chunk(
        self,
        text: str,
        seed: int,
        *,
        cfg_value: float | None = None,
        retry_badcase: bool = True,
    ) -> np.ndarray:
        """Synthesize a single short text chunk into a 1D float32 numpy waveform."""


def resolve_reference_voice(
    voice_source: str = DEFAULT_VOICE_SOURCE,
    ref_wav_path: str | Path | None = None,
    prompt_text: str | None = None,
) -> tuple[Path, str]:
    """Resolve the reference WAV and transcript used for VoxCPM2 Ultimate Cloning.

    Either a curated demo voice (``woman-1``/``woman-2``/``man-1`` downloaded from
    the ``muyleanging/VoxPocket-TTS-Demo`` Space) or a custom ``ref_wav_path``
    paired with its exact Khmer transcript.
    """
    if ref_wav_path is not None:
        path = Path(ref_wav_path)
        if not path.exists():
            raise FileNotFoundError(f"Reference WAV not found: {path}")
        text = (prompt_text or "").strip()
        if not text:
            raise ValueError("prompt_text is required when a custom ref_wav_path is used.")
        return path, unicodedata.normalize("NFC", text)

    if voice_source not in CURATED_VOICES:
        raise ValueError(
            f"Unknown voice_source '{voice_source}'. Choose one of {CURATED_VOICES} "
            "or pass a custom ref_wav_path with prompt_text."
        )

    from huggingface_hub import hf_hub_download

    wav = Path(
        hf_hub_download(
            repo_id=CURATED_VOICE_REPO,
            repo_type="space",
            filename=f"voices/{voice_source}.wav",
        )
    )
    txt = Path(
        hf_hub_download(
            repo_id=CURATED_VOICE_REPO,
            repo_type="space",
            filename=f"voices/{voice_source}.txt",
        )
    )
    text = unicodedata.normalize("NFC", txt.read_text(encoding="utf-8")).strip()
    if not text:
        raise RuntimeError(f"Empty prompt text for curated voice '{voice_source}'.")
    return wav, text


class VoxCPM2Backend:
    """Pretrained openbmb/VoxCPM2 inference backend with Ultimate Cloning prompt cache."""

    def __init__(
        self,
        model_id: str = DEFAULT_MODEL_ID,
        device: str = "auto",
        cfg_value: float = DEFAULT_CFG_VALUE,
        inference_timesteps: int = DEFAULT_STEPS,
        voice_source: str = DEFAULT_VOICE_SOURCE,
        ref_wav_path: str | Path | None = None,
        prompt_text: str | None = None,
        lora_weights_path: str | None = None,
        lora_r: int = 64,
        lora_alpha: int = 128,
        lora_dropout: float = 0.05,
        lora_enable_lm: bool = True,
        lora_enable_dit: bool = True,
        lora_enable_proj: bool = False,
    ) -> None:
        import torch
        from voxcpm.core import VoxCPM
        from voxcpm.model.utils import next_and_close

        # A fine-tuning export may contain its configuration next to the
        # safetensors file. Prefer that metadata so the adapter is constructed
        # with the same rank/targets used during training.
        adapter_config = None
        if lora_weights_path:
            weights_path = Path(lora_weights_path)
            config_path = (
                weights_path / "lora_config.json"
                if weights_path.is_dir()
                else weights_path.with_name("lora_config.json")
            )
            if config_path.exists():
                try:
                    raw_config = json.loads(config_path.read_text(encoding="utf-8"))
                    adapter_config = raw_config.get("lora_config", raw_config)
                    if not isinstance(adapter_config, dict):
                        raise ValueError("lora_config must be a JSON object")
                    logger.info("Loading LoRA metadata from %s", config_path)
                except (OSError, json.JSONDecodeError, ValueError) as exc:
                    raise ValueError(f"Invalid LoRA config {config_path}: {exc}") from exc
            else:
                logger.info("No sidecar LoRA config found at %s; using CLI defaults", config_path)

        if device == "auto":
            resolved_device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            resolved_device = device

        self.device = resolved_device
        self.cfg_value = cfg_value
        self.inference_timesteps = inference_timesteps
        self.model_id = model_id
        self.lora_weights_path = lora_weights_path
        self.lora_config = None
        if lora_weights_path:
            self.lora_config = {
                "r": lora_r,
                "alpha": lora_alpha,
                "dropout": lora_dropout,
                "enable_lm": lora_enable_lm,
                "enable_dit": lora_enable_dit,
                "enable_proj": lora_enable_proj,
            }
            if adapter_config is not None:
                for key in (
                    "r",
                    "alpha",
                    "dropout",
                    "enable_lm",
                    "enable_dit",
                    "enable_proj",
                    "target_modules_lm",
                    "target_modules_dit",
                    "target_proj_modules",
                ):
                    if key in adapter_config:
                        self.lora_config[key] = adapter_config[key]
        self.voice_source = voice_source if ref_wav_path is None else "custom"
        self.ref_wav_path = str(ref_wav_path) if ref_wav_path is not None else None
        self._torch = torch
        self._next_and_close = next_and_close

        ref_path, ref_text = resolve_reference_voice(
            voice_source=voice_source,
            ref_wav_path=ref_wav_path,
            prompt_text=prompt_text,
        )

        logger.info(
            "Loading pretrained TTS model '%s' on device='%s'...",
            model_id,
            resolved_device,
        )
        lora_config = None
        if self.lora_config is not None:
            # The adapter's rank/alpha/targets must match how it was trained,
            # otherwise loading silently has no effect.
            from voxcpm.model.voxcpm import LoRAConfig

            lora_config = LoRAConfig(**self.lora_config)
            logger.info("LoRA adapter config: %s", self.lora_config)
        self._model = VoxCPM.from_pretrained(
            hf_model_id=model_id,
            load_denoiser=False,
            optimize=False,
            device=resolved_device,
            lora_config=lora_config,
            lora_weights_path=lora_weights_path,
        )
        self.sample_rate = int(self._model.tts_model.sample_rate)
        # Build the Ultimate Cloning prompt cache ONCE for fast, consistent batches.
        self._prompt_cache = self._model.tts_model.build_prompt_cache(
            prompt_text=ref_text,
            prompt_wav_path=str(ref_path),
            reference_wav_path=str(ref_path),
        )
        logger.info(
            "Loaded %s (sample_rate=%d Hz) with '%s' cloning prompt ready",
            model_id,
            self.sample_rate,
            self.voice_source,
        )

    def synthesize_chunk(
        self,
        text: str,
        seed: int,
        *,
        cfg_value: float | None = None,
        retry_badcase: bool = True,
    ) -> np.ndarray:
        """Generate waveform for one short Khmer segment using the cached cloning prompt."""
        self._torch.manual_seed(seed)
        if self.device == "cuda" and self._torch.cuda.is_available():
            self._torch.cuda.manual_seed_all(seed)

        gen = self._model.tts_model._generate_with_prompt_cache(
            target_text=text,
            prompt_cache=self._prompt_cache,
            min_len=2,
            max_len=350,
            inference_timesteps=int(self.inference_timesteps),
            cfg_value=float(self.cfg_value if cfg_value is None else cfg_value),
            retry_badcase=bool(retry_badcase),
            streaming=False,
        )
        wav_tensor, _, _ = self._next_and_close(gen)
        arr = np.asarray(wav_tensor.squeeze(0).cpu().numpy(), dtype=np.float32)
        if arr.ndim > 1:
            arr = arr.mean(axis=-1)
        return arr


class MmsVitsBackend:
    """Local or HF-hosted MMS VITS (transformers.VitsModel) inference backend."""

    def __init__(
        self,
        model_id: str,
        model_path: str | Path,
        *,
        device: str = "auto",
        voice_source: str = "mms-vits",
        speaking_rate: float | None = None,
        noise_scale: float | None = None,
        noise_scale_duration: float | None = None,
    ) -> None:
        import importlib.util
        import torch
        from transformers import AutoTokenizer, VitsModel

        self._torch = torch
        self.model_id = model_id
        self.model_path = str(model_path)
        self.lora_weights_path = None
        self.voice_source = voice_source
        self.append_vocab_period = False

        if device == "auto":
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = device

        self._tokenizer = AutoTokenizer.from_pretrained(self.model_path)
        self._model = VitsModel.from_pretrained(self.model_path).to(self.device)
        self._model.eval()

        # Respect the model's own config.json values when overrides are not supplied.
        if speaking_rate is not None:
            self._model.config.speaking_rate = float(speaking_rate)
        if noise_scale is not None:
            self._model.config.noise_scale = float(noise_scale)
        if noise_scale_duration is not None:
            self._model.config.noise_scale_duration = float(noise_scale_duration)

        # Load optional sidecar normalize.py (clean_khmer_text) bundled with a fine-tuned model.
        self._custom_cleaner = None
        norm_path = Path(self.model_path) / "normalize.py"
        if norm_path.is_file():
            try:
                spec = importlib.util.spec_from_file_location("mms_model_normalize", str(norm_path))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    cleaner = getattr(mod, "clean_khmer_text", None)
                    if callable(cleaner):
                        self._custom_cleaner = cleaner
                        logger.info("Loaded sidecar text normalizer from %s", norm_path)
            except Exception as exc:
                logger.warning("Failed to load sidecar normalize.py at %s: %s", norm_path, exc)

        self._vocab_chars = set(self._tokenizer.get_vocab().keys())
        self.sample_rate = int(getattr(self._model.config, "sampling_rate", 16000))
        logger.info(
            "Loaded MMS VITS model %s from %s (sample_rate=%d Hz, device=%s, rate=%.2f, noise=%.2f, dur_noise=%.2f)",
            self.model_id,
            self.model_path,
            self.sample_rate,
            self.device,
            float(getattr(self._model.config, "speaking_rate", 1.0)),
            float(getattr(self._model.config, "noise_scale", 0.667)),
            float(getattr(self._model.config, "noise_scale_duration", 0.8)),
        )

    def prepare_text(self, reference_text: str) -> list[str]:
        """Prepare Khmer text for MMS VITS using sidecar normalize.py when bundled."""
        if self._custom_cleaner is not None:
            text = unicodedata.normalize("NFC", reference_text).replace("\u200B", "").strip()
            if not text:
                return []
            # Expand digits and Khmer numerals into Khmer words before calling normalize.py.
            text = _expand_numbers_for_tts(text.translate(KH_DIGITS))
            # Strip any leftover numeric digits so strict cleaners never raise.
            text = re.sub(r"\d+", "", text)
            cleaned = str(self._custom_cleaner(text)).strip()
            if not cleaned:
                return []
            if len(cleaned) <= MAX_PART_CHARS:
                return [cleaned]
            chunks: list[str] = []
            current = ""
            for phrase in cleaned.split(" "):
                if current and len(current) + 1 + len(phrase) > MAX_PART_CHARS:
                    chunks.append(current)
                    current = phrase
                else:
                    current = f"{current} {phrase}" if current else phrase
            if current:
                chunks.append(current)
            return chunks
        return prepare_mms_text(reference_text, allowed_chars=self._vocab_chars)

    def synthesize_chunk(
        self,
        text: str,
        seed: int,
        *,
        cfg_value: float | None = None,
        retry_badcase: bool = True,
    ) -> np.ndarray:
        """Generate waveform for one short Khmer segment using MMS VITS."""
        del cfg_value, retry_badcase
        self._torch.manual_seed(seed)
        if self.device == "cuda" and self._torch.cuda.is_available():
            self._torch.cuda.manual_seed_all(seed)

        inputs = self._tokenizer(text, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with self._torch.no_grad():
            waveform = self._model(**inputs).waveform
        arr = np.asarray(waveform.squeeze(0).cpu().numpy(), dtype=np.float32)
        if arr.ndim > 1:
            arr = arr.mean(axis=-1)
        if arr.size > 0:
            # Remove DC offset, strip low-end VITS rumble (<80 Hz), and apply 10 ms edge fades.
            arr = arr - float(np.mean(arr))
            if arr.size >= 32 and self.sample_rate >= 8000:
                try:
                    from scipy.signal import butter, filtfilt

                    b, a = butter(2, 80.0 / (0.5 * self.sample_rate), btype="high")
                    arr = filtfilt(b, a, arr).astype(np.float32)
                except Exception:
                    pass
            fade = min(int(0.01 * self.sample_rate), arr.size // 4)
            if fade > 1:
                ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
                arr[:fade] *= ramp
                arr[-fade:] *= ramp[::-1]
        return arr


def _num_to_khmer_words(num_str: str) -> str:
    """Convert an integer digit string to Khmer words."""
    n = int(num_str)
    if n == 0:
        return KH_DIGIT_WORDS["0"]

    def _under_1000(value: int) -> str:
        hundreds, rem = divmod(value, 100)
        tens, ones = divmod(rem, 10)
        out = ""
        if hundreds:
            out += KH_DIGIT_WORDS[str(hundreds)] + "រយ"
        if tens:
            out += KH_TENS[tens]
        if ones:
            out += KH_DIGIT_WORDS[str(ones)]
        return out

    if n >= 1_000_000:
        millions, rem = divmod(n, 1_000_000)
        return _num_to_khmer_words(str(millions)) + "លាន" + (_num_to_khmer_words(str(rem)) if rem else "")

    sen, rem = divmod(n, 100_000)
    mern, rem = divmod(rem, 10_000)
    poan, rem = divmod(rem, 1000)
    out = ""
    for count, unit in ((sen, "សែន"), (mern, "ម៉ឺន"), (poan, "ពាន់")):
        if count:
            out += KH_DIGIT_WORDS[str(count)] + unit
    return out + (_under_1000(rem) if rem else "")


def _expand_numbers_for_tts(text: str) -> str:
    """Expand Arabic/Khmer numerals for clearer Khmer dictation speech.

    Handles grouped integers (1,000), decimals (3.14), simple time (7:30),
    and slash dates (12/05/2026). Unknown formats fall back to digit words.
    """

    def _digits_to_words(digits: str) -> str:
        return " ".join(KH_DIGIT_WORDS[d] for d in digits)

    def _int_to_words(raw: str) -> str:
        # Only valid thousands grouping (1,000) is stripped; anything else
        # (007, 3,14, 1,2,3) is spelled digit by digit instead of being
        # collapsed into a wrong number.
        if re.fullmatch(r"\d{1,3}(,\d{3})+", raw):
            return _num_to_khmer_words(raw.replace(",", ""))
        if not raw.isdigit():
            if raw.replace(",", "") and all(c.isdigit() or c == "," for c in raw):
                return _digits_to_words(raw.replace(",", ""))
            return raw
        if len(raw) > 1 and raw.startswith("0"):
            return _digits_to_words(raw)
        return _num_to_khmer_words(raw)

    def repl(match: re.Match[str]) -> str:
        token = match.group(0)
        try:
            if ":" in token:
                parts = token.split(":")
                if all(p.isdigit() for p in parts):
                    units = ["ម៉ោង", "នាទី", "វិនាទី"]
                    words = [
                        f"{_int_to_words(p)} {units[i] if i < len(units) else 'នាទី'}"
                        for i, p in enumerate(parts)
                    ]
                    return " ".join(words)
                return token
            if "/" in token:
                parts = token.split("/")
                if not all(p.isdigit() for p in parts):
                    return token
                if len(parts) == 3:
                    d, m, y = parts
                    return f"ថ្ងៃទី {_int_to_words(d)} ខែ {_int_to_words(m)} ឆ្នាំ {_int_to_words(y)}"
                if len(parts) == 2:
                    return " លើ ".join(_int_to_words(p) for p in parts)
                return token
            if "." in token:
                parts = token.split(".")
                if len(parts) == 2 and all(parts):
                    return f"{_int_to_words(parts[0])} ចុច {_digits_to_words(parts[1])}"
                if (
                    len(parts) == 3
                    and all(p.isdigit() for p in parts)
                    and len(parts[2]) == 4
                ):
                    d, m, y = parts
                    return f"ថ្ងៃទី {_int_to_words(d)} ខែ {_int_to_words(m)} ឆ្នាំ {_int_to_words(y)}"
                return token
            return _int_to_words(token)
        except (KeyError, ValueError):
            return token

    # Match common numeric forms while avoiding Khmer combining marks.
    return re.sub(r"\d[\d,]*(?:(?:[:/\.])\d+)*", repl, text)


def prepare_tts_text(reference_text: str) -> list[str]:
    """Prepare Khmer reference text for VoxCPM2 without mutating stored text.

    Applies NFC normalization, strips zero-width spaces, expands Khmer repetition
    sign (ៗ) conservatively, expands numbers, and splits long text into <= MAX_PART_CHARS chunks.
    """
    text = unicodedata.normalize("NFC", reference_text).replace("\u200B", "").strip()
    if not text:
        return []

    # Expand Khmer and Arabic numerals to Khmer words before synthesis.
    text = _expand_numbers_for_tts(text.translate(KH_DIGITS))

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
                lambda m: m.group(1) + ((KH_SYLLABLE_RE.findall(m.group(1)) or [""])[-1]),
                text,
            )

    # Collapse whitespace between Khmer letters as recommended by the VoxCPM demo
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


def prepare_mms_text(
    reference_text: str,
    *,
    allowed_chars: set[str] | None = None,
) -> list[str]:
    """Prepare Khmer text for MMS VITS (keeps word spaces and strips OOV punctuation)."""
    text = unicodedata.normalize("NFC", reference_text).replace("\u200B", "").strip()
    if not text:
        return []

    text = _expand_numbers_for_tts(text.translate(KH_DIGITS))

    # Expand Khmer repetition sign (ៗ)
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
            text = " ".join(tok.strip() for tok in expanded if tok.strip())
        except ImportError:
            text = re.sub(
                r"(\S*?)\s*ៗ",
                lambda m: m.group(1) + " " + ((KH_SYLLABLE_RE.findall(m.group(1)) or [""])[-1]),
                text,
            )

    # Split clauses at sentence/clause punctuation so MMS gets natural pauses
    raw_clauses = [
        clause.strip()
        for clause in re.split(r"[។៕?!,;:]+", text)
        if clause.strip()
    ]
    if not raw_clauses:
        raw_clauses = [text]

    word_tokenize_fn = None
    try:
        from khmernltk import word_tokenize as word_tokenize_fn
    except ImportError:
        word_tokenize_fn = None

    chunks: list[str] = []
    for clause in raw_clauses:
        if word_tokenize_fn is not None:
            words = [w.strip() for w in word_tokenize_fn(clause) if w.strip()]
            spaced = " ".join(words)
        else:
            spaced = re.sub(r"\s+", " ", clause).strip()

        if allowed_chars is not None:
            filtered = "".join(
                ch if ch in allowed_chars else (" " if ch.isspace() else "")
                for ch in spaced
            )
            spaced = re.sub(r"\s+", " ", filtered).strip()

        if not spaced:
            continue

        if len(spaced) <= MAX_PART_CHARS:
            chunks.append(spaced)
            continue

        current = ""
        for word in spaced.split(" "):
            if current and len(current) + 1 + len(word) > MAX_PART_CHARS:
                chunks.append(current)
                current = word
            else:
                current = f"{current} {word}" if current else word
        if current:
            chunks.append(current)

    return chunks


def synthesize_text(
    backend: TTSBackend,
    reference_text: str,
    seed: int = 42,
    exercise_type: str | None = None,
    *,
    repeat_vocab: bool = True,
    pause_seconds: float = PAUSE_SECONDS,
    vocab_repeat_pause_seconds: float = VOCAB_REPEAT_PAUSE_SECONDS,
    edge_pad_seconds: float = EDGE_PAD_SECONDS,
    vocab_cfg_value: float = VOCAB_CFG_VALUE,
) -> tuple[np.ndarray, int]:
    """Synthesize full exercise text by concatenating chunk waveforms.

    Vocabulary items are read twice with a short pause (matching the Colab
    generator), and every clip is peak-normalized and edge-padded.
    """
    prepare_fn = getattr(backend, "prepare_text", None)
    parts = prepare_fn(reference_text) if callable(prepare_fn) else prepare_tts_text(reference_text)
    if not parts:
        raise ValueError("Cannot synthesize empty text")

    is_vocab = exercise_type == "vocabulary"
    append_period = bool(getattr(backend, "append_vocab_period", True))
    sr = backend.sample_rate
    gap = np.zeros(int(pause_seconds * sr), dtype=np.float32)
    pieces: list[np.ndarray] = []

    for idx, part in enumerate(parts):
        chunk = f"{part}។" if (is_vocab and append_period and not part.endswith("។")) else part
        wav = backend.synthesize_chunk(
            chunk,
            seed=seed + idx,
            cfg_value=vocab_cfg_value if is_vocab else None,
            retry_badcase=not is_vocab,
        )
        pieces.append(wav)
        if idx < len(parts) - 1:
            pieces.append(gap)

    core = np.concatenate(pieces) if len(pieces) > 1 else pieces[0]
    if is_vocab and repeat_vocab:
        repeat_gap = np.zeros(int(vocab_repeat_pause_seconds * sr), dtype=np.float32)
        core = np.concatenate([core, repeat_gap, core])

    peak = float(np.max(np.abs(core))) if core.size else 0.0
    if peak > 1e-4:
        core = np.clip(core * (PEAK_TARGET / peak), -1.0, 1.0)

    edge_pad = np.zeros(int(edge_pad_seconds * sr), dtype=np.float32)
    combined = np.concatenate([edge_pad, core, edge_pad])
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
        return {
            item["exercise_id"]: item
            for item in data["items"]
            if isinstance(item, dict) and "exercise_id" in item
        }
    logger.warning("Manifest %s has an unexpected shape; ignoring it.", manifest_path)
    return {}


def _load_manifest_meta(manifest_path: Path) -> dict[str, Any]:
    """Return manifest-level generation metadata (voice, params) if present."""
    if not manifest_path.exists():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: data[k] for k in ("voice_source", "generation_params") if k in data}


def save_manifest(
    manifest_path: Path,
    records: dict[str, dict[str, Any]],
    model_id: str = DEFAULT_MODEL_ID,
    lora_weights: str | None = None,
    voice_source: str | None = None,
    generation_params: dict[str, Any] | None = None,
) -> Path:
    """Write audio generation manifest JSON safely."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "model_id": model_id,
        "lora_weights": lora_weights,
    }
    if voice_source is not None:
        payload["voice_source"] = voice_source
    if generation_params:
        payload["generation_params"] = generation_params
    payload.update(
        {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "total_records": len(records),
            "items": list(records.values()),
        }
    )
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest_path


def _exercise_seed(base_seed: int, exercise_id: str) -> int:
    """Derive a stable per-exercise seed from its id.

    Keeps generated audio reproducible regardless of list order, ``--limit``
    or which exercises are filtered in, unlike a position-based seed.
    """
    digest = hashlib.sha256(exercise_id.encode("utf-8")).hexdigest()
    return (int(base_seed) + int(digest[:8], 16)) % (2**31 - 1)


def _manifest_config_matches(
    existing: dict[str, Any],
    manifest_meta: dict[str, Any],
    generation_params: dict[str, Any],
    voice_source: str | None,
) -> bool:
    """Check that stored audio was generated with the current configuration.

    Manifests written by the Colab notebook use different key names (per-item
    ``voice_source``, ``steps`` instead of ``inference_timesteps``), so only
    keys present in both are compared. A record without any stored
    configuration is treated as a mismatch so it gets regenerated once.
    """
    stored = dict(
        existing.get("generation_params")
        or manifest_meta.get("generation_params")
        or {}
    )
    for legacy in ("steps", "seed", "cfg_value"):
        if legacy in stored:
            continue
        if legacy in existing:
            stored[legacy] = existing[legacy]
        elif legacy in manifest_meta:
            stored[legacy] = manifest_meta[legacy]
    if "steps" in stored and "inference_timesteps" not in stored:
        stored["inference_timesteps"] = stored.pop("steps")
    if not stored:
        return False
    stored_voice = existing.get("voice_source") or manifest_meta.get("voice_source")
    if stored_voice not in (None, voice_source):
        return False
    compared = 0
    for key, value in generation_params.items():
        if key not in stored:
            # A newly tracked setting (e.g. a LoRA adapter) means the stored
            # audio cannot be proven current -> regenerate.
            if key == "lora_weights":
                return False
            continue
        compared += 1
        if stored[key] != value:
            return False
    return compared > 0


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
    manifest_meta = _load_manifest_meta(manifest_path)
    model_id = getattr(backend, "model_id", DEFAULT_MODEL_ID)
    lora_weights = getattr(backend, "lora_weights_path", None)
    voice_source = getattr(backend, "voice_source", None)
    generation_params = {
        "seed": seed,
        "cfg_value": getattr(backend, "cfg_value", DEFAULT_CFG_VALUE),
        "inference_timesteps": getattr(backend, "inference_timesteps", DEFAULT_STEPS),
        "max_part_chars": MAX_PART_CHARS,
        "pause_seconds": PAUSE_SECONDS,
        "vocab_repeat_pause_seconds": VOCAB_REPEAT_PAUSE_SECONDS,
        "edge_pad_seconds": EDGE_PAD_SECONDS,
        "vocab_cfg_value": VOCAB_CFG_VALUE,
        "peak_target": PEAK_TARGET,
    }
    ref_wav_path = getattr(backend, "ref_wav_path", None)
    if ref_wav_path:
        generation_params["ref_wav_path"] = ref_wav_path
    lora_config = getattr(backend, "lora_config", None)
    if lora_weights:
        generation_params["lora_weights"] = str(lora_weights)
    if lora_config:
        generation_params["lora_config"] = lora_config

    counts = {"generated": 0, "skipped_existing": 0, "failed": 0}

    for ex in exercises:
        ex_id = str(ex["exercise_id"])
        ref_text = str(ex["reference_text"])
        digest = text_sha256(ref_text)
        wav_path = audio_dir / f"{ex_id}.wav"
        rel_path = f"audio/generated/{ex_id}.wav"

        existing = manifest.get(ex_id)
        if (
            not force
            and existing
            and existing.get("generation_status") == "generated"
            and existing.get("text_sha256") == digest
            and _manifest_config_matches(
                existing, manifest_meta, generation_params, voice_source
            )
            and wav_path.exists()
            and wav_path.stat().st_size > 44
        ):
            # A manifest entry is not proof that the WAV is audible; revalidate
            # before trusting an existing file.
            existing_validation = validate_audio_file(wav_path, ex_id)
            if existing_validation.is_valid:
                counts["skipped_existing"] += 1
                continue
            logger.warning(
                "Existing audio for %s failed validation (%s); regenerating.",
                ex_id,
                ", ".join(existing_validation.issues),
            )

        try:
            audio_arr, sr = synthesize_text(
                backend,
                ref_text,
                seed=_exercise_seed(seed, ex_id),
                exercise_type=ex.get("exercise_type"),
            )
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
            # Never leave an old WAV behind: a later disk scan would mistake it
            # for the failed regeneration's output.
            if wav_path.exists():
                wav_path.unlink()
                logger.warning("Removed stale WAV for failed regeneration: %s", wav_path)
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

        save_manifest(
            manifest_path,
            manifest,
            model_id=model_id,
            lora_weights=lora_weights,
            voice_source=voice_source,
            generation_params=generation_params,
        )

    return {
        "manifest_path": str(manifest_path),
        "counts": counts,
    }

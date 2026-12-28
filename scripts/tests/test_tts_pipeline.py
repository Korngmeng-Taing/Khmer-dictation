"""Unit tests for the VoxCPM2 TTS generation and validation pipeline."""

import json
from pathlib import Path

import numpy as np
import soundfile as sf

from tts_pipeline.synthesizer import (
    generate_batch_audio,
    load_manifest,
    prepare_tts_text,
    synthesize_text,
)
from tts_pipeline.validator import validate_audio_directory, validate_audio_file


class FakeTTSBackend:
    """Deterministic sine-wave TTS backend for testing pipeline logic."""

    sample_rate = 44100
    model_id = "openbmb/VoxCPM2"
    lora_weights_path = None
    voice_source = "woman-1"
    cfg_value = 2.0
    inference_timesteps = 12

    def __init__(self, fail_on: set[str] | None = None) -> None:
        self.calls: list[str] = []
        self.fail_on = fail_on or set()

    def synthesize_chunk(
        self,
        text: str,
        seed: int,
        *,
        cfg_value: float | None = None,
        retry_badcase: bool = True,
    ) -> np.ndarray:
        if any(bad in text for bad in self.fail_on):
            raise RuntimeError("Simulated TTS failure")
        self.calls.append(text)
        t = np.linspace(0, 0.5, int(self.sample_rate * 0.5), endpoint=False, dtype=np.float32)
        return 0.2 * np.sin(2 * np.pi * 440.0 * t)


def test_prepare_tts_text_chunks_long_khmer_sentences() -> None:
    """Long Khmer sentences are split into chunks <= 110 chars without losing text."""
    long_text = " ".join(["សួស្តីបងប្អូនទាំងអស់គ្នាថ្ងៃនេះយើងរៀនភាសាខ្មែរ។"] * 5)
    parts = prepare_tts_text(long_text)
    assert len(parts) >= 2
    assert all(len(p) <= 110 for p in parts)


def test_prepare_tts_text_expands_numbers_dates_and_time() -> None:
    """Common numeric forms are expanded to Khmer words for dictation clarity."""
    text = "ម៉ោង7:30 ថ្ងៃ12/05/2026 មាន១,០០០ កីឡូ 3.14"
    parts = prepare_tts_text(text)
    assert len(parts) == 1
    out = parts[0]
    assert "7" not in out and "30" not in out
    assert "ម៉ោង" in out and "នាទី" in out
    assert "ថ្ងៃទី" in out and "ខែ" in out and "ឆ្នាំ" in out
    assert "មួយពាន់" in out
    assert "ចុច" in out


def test_prepare_tts_text_number_expansion_never_crashes() -> None:
    """Multi-separator numerics are handled or left verbatim, never raised."""
    for raw in ("14.12.2026", "1:2:3", "10:20:30", "1/2/3/4", "12.5.6.7"):
        parts = prepare_tts_text(raw)
        assert len(parts) == 1
    dated = prepare_tts_text("14.12.2026")[0]
    assert "ថ្ងៃទី" in dated and "ឆ្នាំ" in dated
    clock = prepare_tts_text("10:20:30")[0]
    assert "ម៉ោង" in clock and "នាទី" in clock and "វិនាទី" in clock


def test_prepare_tts_text_does_not_merge_ambiguous_commas() -> None:
    """Only real thousands grouping is collapsed; 007 and 3,14 stay digit words."""
    assert "មួយពាន់" in prepare_tts_text("1,000")[0]
    assert prepare_tts_text("007")[0] == "សូន្យសូន្យប្រាំពីរ"
    assert prepare_tts_text("3,14")[0] == "បីមួយបួន"
    assert "ដប់បួន" not in prepare_tts_text("3,14")[0]


def test_synthesize_text_repeats_vocabulary_with_edge_padding() -> None:
    """Vocabulary items are read twice with a pause; clips get edge padding."""
    backend = FakeTTSBackend()
    sentence, sr = synthesize_text(backend, "សួស្តី")
    vocab, vocab_sr = synthesize_text(backend, "សួស្តី", exercise_type="vocabulary")

    assert sr == vocab_sr == 44100
    assert vocab.size > sentence.size
    assert backend.calls[-1].endswith("។")
    # Edge padding: 0.35s of silence on each side of every clip.
    pad = int(0.35 * sr)
    assert np.all(sentence[:pad] == 0.0)
    assert np.all(sentence[-pad:] == 0.0)


def test_generate_batch_audio_writes_wav_and_skips_unchanged(tmp_path: Path) -> None:
    """Batch generator saves WAV + manifest and skips unchanged exercises on rerun."""
    backend = FakeTTSBackend()
    exercises = [
        {"exercise_id": "ex_001", "reference_text": "សួស្តីបងប្អូន។"},
        {"exercise_id": "ex_002", "reference_text": "អរគុណច្រើន។"},
    ]

    first = generate_batch_audio(exercises, backend=backend, audio_dir=tmp_path)
    assert first["counts"] == {"generated": 2, "skipped_existing": 0, "failed": 0}
    assert (tmp_path / "ex_001.wav").exists()
    assert (tmp_path / "ex_002.wav").exists()

    manifest = load_manifest(tmp_path / "manifest.json")
    assert manifest["ex_001"]["sample_rate"] == 44100
    assert manifest["ex_001"]["file_format"] == "wav"
    assert manifest["ex_001"]["generation_status"] == "generated"

    manifest_payload = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest_payload["voice_source"] == "woman-1"
    assert manifest_payload["model_id"] == "openbmb/VoxCPM2"
    assert manifest_payload["generation_params"]["seed"] == 42
    assert manifest_payload["generation_params"]["max_part_chars"] == 110

    second = generate_batch_audio(exercises, backend=backend, audio_dir=tmp_path)
    assert second["counts"] == {"generated": 0, "skipped_existing": 2, "failed": 0}


def test_generate_batch_audio_logs_failure_without_crashing(tmp_path: Path) -> None:
    """Failures on one exercise are recorded in manifest while others succeed."""
    backend = FakeTTSBackend(fail_on={"FAIL"})
    exercises = [
        {"exercise_id": "ex_ok", "reference_text": "សួស្តី"},
        {"exercise_id": "ex_bad", "reference_text": "FAIL text"},
    ]
    res = generate_batch_audio(exercises, backend=backend, audio_dir=tmp_path)
    assert res["counts"]["generated"] == 1
    assert res["counts"]["failed"] == 1

    manifest = load_manifest(tmp_path / "manifest.json")
    assert manifest["ex_bad"]["generation_status"] == "failed"
    assert "Simulated TTS failure" in manifest["ex_bad"]["error"]


def test_validate_audio_file_checks_valid_missing_empty_and_silent(tmp_path: Path) -> None:
    """Validator catches missing, empty, silent, and valid WAV files accurately."""
    missing = validate_audio_file(tmp_path / "missing.wav")
    assert missing.is_valid is False
    assert "file_missing" in missing.issues

    empty_wav = tmp_path / "empty.wav"
    empty_wav.write_bytes(b"RIFF" + b"\x00" * 10)
    empty_res = validate_audio_file(empty_wav)
    assert empty_res.is_valid is False

    silent_wav = tmp_path / "silent.wav"
    sf.write(str(silent_wav), np.zeros(44100, dtype=np.float32), 44100)
    silent_res = validate_audio_file(silent_wav)
    assert silent_res.is_valid is False
    assert any("near_silent" in issue for issue in silent_res.issues)

    valid_wav = tmp_path / "valid.wav"
    audio, sr = synthesize_text(FakeTTSBackend(), "សួស្តី")
    sf.write(str(valid_wav), audio, sr, subtype="PCM_16")
    dir_report = validate_audio_directory(tmp_path)
    assert dir_report["total_files"] == 3  # empty.wav, silent.wav, valid.wav
    assert dir_report["valid_files"] == 1
    assert dir_report["invalid_files"] == 2
    assert dir_report["warning_count"] >= 0
    assert all("warnings" in r for r in dir_report["results"])

def test_generate_batch_audio_regenerates_invalid_existing_wav(tmp_path: Path) -> None:
    """A manifest entry does not make a silent/corrupt WAV trustworthy."""
    backend = FakeTTSBackend()
    exercises = [{"exercise_id": "ex_001", "reference_text": "??????"}]
    generate_batch_audio(exercises, backend=backend, audio_dir=tmp_path)

    sf.write(str(tmp_path / "ex_001.wav"), np.zeros(44100, dtype=np.float32), 44100)
    second = generate_batch_audio(exercises, backend=backend, audio_dir=tmp_path)
    assert second["counts"] == {"generated": 1, "skipped_existing": 0, "failed": 0}
    assert validate_audio_file(tmp_path / "ex_001.wav").is_valid


def test_failed_forced_regeneration_removes_old_wav(tmp_path: Path) -> None:
    """Failed forced regeneration must not leave stale audio behind."""
    exercises = [{"exercise_id": "ex_001", "reference_text": "??????"}]
    generate_batch_audio(exercises, backend=FakeTTSBackend(), audio_dir=tmp_path)
    assert (tmp_path / "ex_001.wav").exists()

    failing = FakeTTSBackend(fail_on={"??????"})
    result = generate_batch_audio(exercises, backend=failing, audio_dir=tmp_path, force=True)
    assert result["counts"]["failed"] == 1
    assert not (tmp_path / "ex_001.wav").exists()


def test_prepare_mms_text_preserves_word_spaces_and_filters_oov() -> None:
    """MMS text prep should keep word spaces and drop OOV punctuation like ។."""
    from tts_pipeline.synthesizer import prepare_mms_text

    allowed = set(" សួស្តីកម្ពុជា")
    chunks = prepare_mms_text("សួស្តី កម្ពុជា។", allowed_chars=allowed)
    assert chunks == ["សួស្តី កម្ពុជា"]
    assert "។" not in chunks[0]
    assert " " in chunks[0]

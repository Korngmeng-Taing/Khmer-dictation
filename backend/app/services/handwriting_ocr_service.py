"""CPU-based Khmer handwriting recognition using mengheang/khmer-handwritten-ocr."""

from __future__ import annotations

import base64
import binascii
import io
import logging
import sys
import threading
import unicodedata
from typing import Any

import numpy as np
from fastapi import HTTPException, status
from PIL import Image, ImageFilter, ImageOps

logger = logging.getLogger(__name__)

HANDWRITING_MODEL_ID = "mengheang/khmer-handwritten-ocr"
_OCR_LOCK = threading.Lock()
_OCR_INSTANCE: Any = None


def _decode_canvas_image(image_base64: str) -> Image.Image:
    """Decode base64 data URL or raw base64 bytes into a white-backed RGB image."""
    payload = image_base64.strip()
    if "," in payload and payload.lower().startswith("data:image"):
        payload = payload.split(",", 1)[1]

    # Reject oversized payloads before allocating the decoded bytes.
    if len(payload) > 7_100_000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image payload exceeds 5 MB limit.",
        )

    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 image payload.",
        ) from exc

    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image payload exceeds 5 MB limit.",
        )

    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to decode canvas image.",
        ) from exc

    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        white_bg.alpha_composite(rgba)
        return white_bg.convert("RGB")
    return img.convert("RGB")


def _crop_ink_bounds(img: Image.Image, pad: int = 20) -> tuple[Image.Image, bool]:
    """Crop empty white canvas margin around drawn strokes; return (image, has_ink)."""
    gray = img.convert("L")
    inverted = ImageOps.invert(gray)
    mask = inverted.point(lambda p: 255 if p > 25 else 0)
    bbox = mask.getbbox()
    if bbox is None:
        return img, False

    x0, y0, x1, y1 = bbox
    cropped = img.crop(
        (
            max(0, x0 - pad),
            max(0, y0 - pad),
            min(img.width, x1 + pad),
            min(img.height, y1 + pad),
        )
    )
    return cropped, True


def _split_lines_by_ink_projection(
    img: Image.Image,
    min_gap_px: int = 14,
    min_line_px: int = 16,
    pad: int = 16,
) -> list[Image.Image]:
    """Split stacked handwriting lines using horizontal white-space valleys."""
    gray = np.asarray(img.convert("L"))
    ink_per_row = (gray < 230).sum(axis=1)
    has_ink_row = ink_per_row > 0

    bands: list[tuple[int, int]] = []
    in_band = False
    start = 0
    for y, active in enumerate(has_ink_row):
        if active and not in_band:
            start = y
            in_band = True
        elif not active and in_band:
            bands.append((start, y))
            in_band = False
    if in_band:
        bands.append((start, len(has_ink_row)))

    if not bands:
        return []

    # Merge bands separated by tiny gaps (e.g., separated Khmer top/bottom marks)
    merged: list[tuple[int, int]] = [bands[0]]
    for s, e in bands[1:]:
        ps, pe = merged[-1]
        if s - pe < min_gap_px:
            merged[-1] = (ps, e)
        else:
            merged.append((s, e))

    merged = [(s, e) for s, e in merged if (e - s) >= min_line_px]
    if len(merged) <= 1:
        return []

    crops: list[Image.Image] = []
    for s, e in merged:
        band_img = img.crop(
            (0, max(0, s - pad), img.width, min(img.height, e + pad))
        )
        tight, has_ink = _crop_ink_bounds(band_img, pad=pad)
        if has_ink:
            crops.append(tight)
    return crops


def get_khmer_ocr() -> Any:
    """Lazily download and initialize the singleton KhmerOCR model on CPU."""
    global _OCR_INSTANCE
    if _OCR_INSTANCE is not None:
        return _OCR_INSTANCE

    with _OCR_LOCK:
        if _OCR_INSTANCE is not None:
            return _OCR_INSTANCE

        try:
            from huggingface_hub import snapshot_download
        except ImportError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Handwriting OCR dependencies are not installed on the server.",
            ) from exc

        logger.info("Loading handwriting OCR model %s ...", HANDWRITING_MODEL_ID)
        try:
            cache_folder = snapshot_download(repo_id=HANDWRITING_MODEL_ID)
        except Exception as exc:
            logger.warning("Could not download handwriting OCR model: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Handwriting OCR model is unavailable on the server.",
            ) from exc
        if cache_folder not in sys.path:
            sys.path.insert(0, cache_folder)

        try:
            from khmer_ocr import KhmerOCR  # type: ignore[import-not-found]

            # use_lm=False keeps dictation evaluation honest without LM autocorrect
            _OCR_INSTANCE = KhmerOCR(cache_folder, use_lm=False, device="cpu")
        except Exception as exc:
            logger.warning("Could not initialize handwriting OCR model: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Handwriting OCR dependencies are not installed on the server.",
            ) from exc
        logger.info("Loaded KhmerOCR from %s", cache_folder)
        return _OCR_INSTANCE


def warmup_khmer_ocr() -> None:
    """Warm up KhmerOCR model weights on CPU in background without failing startup."""
    try:
        get_khmer_ocr()
    except Exception as exc:
        logger.warning("Background OCR warmup skipped/failed: %s", exc)


def _prepare_crop_for_ocr(crop: Image.Image) -> Image.Image:
    """Gently reinforce ultra-thin ink strokes on large crops before 64px downscale."""
    if crop.height < 110 or crop.width < 12:
        return crop
    gray = np.asarray(crop.convert("L"))
    fg = gray < 180
    fg_count = int(fg.sum())
    if fg_count < 24:
        return crop
    interior = (
        fg[:-2, 1:-1]
        & fg[2:, 1:-1]
        & fg[1:-1, :-2]
        & fg[1:-1, 2:]
    )
    interior_fraction = float(interior.sum()) / float(fg_count)
    if interior_fraction < 0.48:
        return crop.filter(ImageFilter.MinFilter(3))
    return crop


def _read_crop_text(ocr: Any, crop: Image.Image) -> str:
    """Run CPU OCR on one normalized line crop and return NFC Khmer text."""
    prepared = _prepare_crop_for_ocr(crop)
    return unicodedata.normalize("NFC", str(ocr.read(prepared, use_lm=False) or "")).strip()


def _is_khmer_char(ch: str) -> bool:
    code = ord(ch)
    return (0x1780 <= code <= 0x17FF) or (0x19E0 <= code <= 0x19FF)


def join_khmer_lines(lines: list[str], join_mode: str = "auto") -> str:
    """Join multi-line Khmer OCR outputs seamlessly or with spaces per line."""
    cleaned = [ln.strip() for ln in lines if ln and ln.strip()]
    if not cleaned:
        return ""
    if join_mode == "space":
        return " ".join(cleaned)
    out = cleaned[0]
    for nxt in cleaned[1:]:
        prev_ch = out[-1]
        next_ch = nxt[0]
        if next_ch in "។៕?!.,;:":
            out += nxt
        elif _is_khmer_char(prev_ch) and prev_ch not in "។៕" and _is_khmer_char(next_ch):
            out += nxt
        else:
            out += f" {nxt}"
    return out


def recognize_handwritten_image(
    image_base64: str | None = None,
    multi_line: bool = False,
    line_images_base64: list[str] | None = None,
    join_mode: str = "auto",
) -> tuple[str, list[str]]:
    """Run Khmer handwriting OCR on pre-split line images or a full canvas image."""
    # Preferred path: frontend rendered clean per-row stroke images
    if line_images_base64:
        prepared_crops: list[Image.Image] = []
        for raw_b64 in line_images_base64:
            rgb = _decode_canvas_image(raw_b64)
            cropped, has_ink = _crop_ink_bounds(rgb, pad=24)
            if has_ink:
                prepared_crops.append(cropped)
        if not prepared_crops:
            return "", []
        ocr = get_khmer_ocr()
        texts = [_read_crop_text(ocr, crop) for crop in prepared_crops]
        texts = [t for t in texts if t]
        return join_khmer_lines(texts, join_mode=join_mode), texts

    if not image_base64:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide image_base64 or line_images_base64.",
        )

    rgb_img = _decode_canvas_image(image_base64)
    cropped, has_ink = _crop_ink_bounds(rgb_img, pad=24)
    if not has_ink:
        return "", []

    ocr = get_khmer_ocr()
    if multi_line:
        proj_crops = _split_lines_by_ink_projection(cropped)
        if proj_crops:
            texts = [_read_crop_text(ocr, crop) for crop in proj_crops]
            texts = [t for t in texts if t]
            if texts:
                return join_khmer_lines(texts, join_mode=join_mode), texts

        try:
            detected = ocr.read_page(cropped, use_lm=False)
        except Exception:
            detected = []
        texts = [
            unicodedata.normalize("NFC", str(item.get("text") or "")).strip()
            for item in detected
            if str(item.get("text") or "").strip()
        ]
        if texts:
            return join_khmer_lines(texts, join_mode=join_mode), texts

    single_text = _read_crop_text(ocr, cropped)
    return single_text, ([single_text] if single_text else [])

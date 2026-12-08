"""Schemas for Khmer handwriting recognition from canvas images."""

from typing import Literal

from pydantic import BaseModel, Field


class HandwritingRecognizeRequest(BaseModel):
    """Base64-encoded PNG/JPEG canvas image(s) for Khmer handwriting OCR."""

    image_base64: str | None = Field(default=None, min_length=16, max_length=7_000_000)
    line_images_base64: list[str] | None = Field(default=None, max_length=12)
    multi_line: bool = False
    join_mode: Literal["auto", "space"] = "auto"


class HandwritingRecognizeResponse(BaseModel):
    """Recognized Khmer Unicode text from the handwriting canvas."""

    text: str
    line_count: int = 1
    lines: list[str] = Field(default_factory=list)
    model_id: str = "mengheang/khmer-handwritten-ocr"

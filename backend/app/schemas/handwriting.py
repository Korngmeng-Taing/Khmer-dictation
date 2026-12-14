"""Schemas for Khmer handwriting recognition from canvas images."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

# Base64 of a 5 MB image is ~6.7 MB of text; cap every image string so a
# single oversized item cannot exhaust memory before decoding.
MAX_IMAGE_BASE64_CHARS = 7_000_000

ImageBase64 = Annotated[str, Field(min_length=16, max_length=MAX_IMAGE_BASE64_CHARS)]


class HandwritingRecognizeRequest(BaseModel):
    """Base64-encoded PNG/JPEG canvas image(s) for Khmer handwriting OCR."""

    image_base64: ImageBase64 | None = None
    line_images_base64: list[ImageBase64] | None = Field(default=None, max_length=12)
    multi_line: bool = False
    join_mode: Literal["auto", "space"] = "auto"


class HandwritingRecognizeResponse(BaseModel):
    """Recognized Khmer Unicode text from the handwriting canvas."""

    text: str
    line_count: int = 1
    lines: list[str] = Field(default_factory=list)
    model_id: str = "mengheang/khmer-handwritten-ocr"

"""Dictation evaluation and handwriting OCR endpoints."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.rate_limit import HANDWRITING_LIMIT, SUBMIT_LIMIT, limiter
from app.db.session import get_db
from app.schemas.dictation import DictationSubmitRequest, DictationSubmitResponse
from app.schemas.handwriting import (
    HandwritingRecognizeRequest,
    HandwritingRecognizeResponse,
)
from app.services.dictation_service import submit_dictation_attempt
from app.services.handwriting_ocr_service import (
    HANDWRITING_MODEL_ID,
    recognize_handwritten_image,
)

router = APIRouter(prefix="/api/dictation", tags=["dictation"])


@router.post(
    "/submit",
    response_model=DictationSubmitResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit(SUBMIT_LIMIT)
def submit_dictation(
    payload: DictationSubmitRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> DictationSubmitResponse:
    """Evaluate a student's Khmer dictation answer and save the attempt."""
    return submit_dictation_attempt(
        db=db,
        session_id=payload.session_id,
        exercise_id=payload.exercise_id,
        submitted_answer=payload.submitted_answer,
        client_attempt_id=payload.client_attempt_id,
    )


@router.post(
    "/recognize-handwriting",
    response_model=HandwritingRecognizeResponse,
    status_code=status.HTTP_200_OK,
)
@limiter.limit(HANDWRITING_LIMIT)
def recognize_handwriting(
    payload: HandwritingRecognizeRequest,
    request: Request,
    response: Response,
) -> HandwritingRecognizeResponse:
    """Recognize Khmer Unicode text from a student's handwriting canvas image."""
    text, lines = recognize_handwritten_image(
        image_base64=payload.image_base64,
        multi_line=payload.multi_line,
        line_images_base64=payload.line_images_base64,
        join_mode=payload.join_mode,
    )
    return HandwritingRecognizeResponse(
        text=text,
        line_count=len(lines),
        lines=lines,
        model_id=HANDWRITING_MODEL_ID,
    )

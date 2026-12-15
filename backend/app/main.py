"""FastAPI application entry point for KhmerDictation."""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api.dictation import router as dictation_router
from app.api.exercises import router as exercises_router
from app.api.health import router as health_router
from app.api.sessions import router as sessions_router
from app.api.admin import router as admin_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import limiter
from app.core.request_id import get_or_create_request_id
from app.services.handwriting_ocr_service import warmup_khmer_ocr

logger = logging.getLogger(__name__)


async def rate_limit_exceeded_handler(
    _: Request, __: RateLimitExceeded
) -> JSONResponse:
    """Return 429 with a ``detail`` string so the frontend ApiError shows a friendly message."""
    return JSONResponse(
        status_code=429,
        content={
            "detail": "Too many requests. Please wait a moment and try again."
        },
        headers={"Retry-After": "60"},
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Log startup and shutdown lifecycle events."""
    settings = get_settings()
    logger.info("Starting %s (%s)", settings.app_name, settings.app_env)
    if settings.ocr_warmup_enabled:
        threading.Thread(target=warmup_khmer_ocr, daemon=True, name="ocr-warmup").start()
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    # Hide interactive API docs when running in production.
    is_production = settings.app_env.strip().lower() in {"production", "prod"}
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Khmer listening, dictation, and spelling evaluation API",
        lifespan=lifespan,
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
    )

    application.state.limiter = limiter
    application.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = get_or_create_request_id(request)
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    application.include_router(health_router)
    application.include_router(sessions_router)
    application.include_router(exercises_router)
    application.include_router(dictation_router)
    application.include_router(admin_router)
    return application


app = create_app()

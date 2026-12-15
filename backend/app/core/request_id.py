"""Request correlation ID middleware helpers."""

from __future__ import annotations

import uuid

from fastapi import Request


def get_or_create_request_id(request: Request) -> str:
    """Accept a bounded client ID for tracing or generate a safe one."""
    supplied = request.headers.get("X-Request-ID", "").strip()
    if supplied and len(supplied) <= 128 and all(ch.isalnum() or ch in "-_." for ch in supplied):
        return supplied
    return str(uuid.uuid4())

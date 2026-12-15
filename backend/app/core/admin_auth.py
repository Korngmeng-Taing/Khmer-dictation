"""Minimal API-key protection for the initial admin panel."""

import secrets

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings


def require_admin(request: Request, settings: Settings = Depends(get_settings)) -> None:
    configured = settings.admin_api_key.strip()
    supplied = request.headers.get("Authorization", "")
    token = supplied.removeprefix("Bearer ").strip()
    if not configured or not token or not secrets.compare_digest(token, configured):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin authentication required.")

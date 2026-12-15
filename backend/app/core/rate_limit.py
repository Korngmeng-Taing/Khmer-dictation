"""Rate limiting for unauthenticated, abuse-prone endpoints.

The API has no auth by design, so per-client rate limits are the main
protection against floods on the CPU-heavy handwriting OCR endpoint and
against rapid anonymous session creation.
"""

import ipaddress
import os

from fastapi import Request
from slowapi import Limiter

# Per-client limits per minute. Generous enough for a classroom behind a
# shared NAT IP, low enough to keep a single client from saturating the
# CPU-bound OCR worker.
HANDWRITING_LIMIT = "30/minute"
SUBMIT_LIMIT = "120/minute"
SESSION_CREATE_LIMIT = "60/minute"


def _is_trusted_proxy(host: str) -> bool:
    """True when the direct peer is a loopback/private address.

    Only nginx (inside the compose network) or a local operator can be the
    peer in those cases, so their ``X-Forwarded-For`` header can be trusted.
    A client reaching the published port directly has a public peer address
    and can therefore not spoof its rate-limit bucket.
    """
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return addr.is_loopback or addr.is_private


def client_key(request: Request) -> str:
    """Identify the client for rate-limit bucketing.

    Uses the right-most ``X-Forwarded-For`` entry (the one appended by our
    nginx reverse proxy) only when the direct peer is a trusted proxy.
    Otherwise falls back to the peer address so a spoofed header cannot
    bypass the limits.
    """
    peer = request.client.host if request.client else ""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and _is_trusted_proxy(peer):
        return forwarded.split(",")[-1].strip()
    if peer:
        return peer
    return "unknown"


limiter = Limiter(
    key_func=client_key,
    # Compose uses Redis in deployment; memory storage remains the safe local
    # default for tests and one-process development runs.
    storage_uri=os.getenv("RATE_LIMIT_STORAGE_URI", "memory://"),
    headers_enabled=True,
)

"""Rate limiting for unauthenticated, abuse-prone endpoints.

The API has no auth by design, so per-client rate limits are the main
protection against floods on the CPU-heavy handwriting OCR endpoint and
against rapid anonymous session creation.
"""

from fastapi import Request
from slowapi import Limiter

# Per-client limits per minute. Generous enough for a classroom behind a
# shared NAT IP, low enough to keep a single client from saturating the
# CPU-bound OCR worker.
HANDWRITING_LIMIT = "30/minute"
SUBMIT_LIMIT = "120/minute"
SESSION_CREATE_LIMIT = "60/minute"


def client_key(request: Request) -> str:
    """Identify the client for rate-limit bucketing.

    Prefers the right-most ``X-Forwarded-For`` entry (the one appended by
    our nginx reverse proxy) so per-client buckets survive the proxy hop.
    Falls back to the direct peer address when the header is absent.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    if request.client:
        return request.client.host
    return "unknown"


limiter = Limiter(
    key_func=client_key,
    storage_uri="memory://",
    headers_enabled=True,
)

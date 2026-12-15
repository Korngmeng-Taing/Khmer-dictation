"""Delete expired anonymous sessions and their attempts."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.cleanup_service import delete_expired_sessions  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Delete expired anonymous sessions.")
    parser.add_argument("--retention-days", type=int, default=None)
    args = parser.parse_args()
    days = args.retention_days or get_settings().session_retention_days
    if days < 1:
        parser.error("--retention-days must be at least 1")
    with SessionLocal() as db:
        deleted = delete_expired_sessions(db, days)
    print(f"Deleted {deleted} expired session(s) older than {days} days.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

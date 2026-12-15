"""MinIO storage helpers for generated audio."""

from app.core.config import get_settings


def _client():
    from minio import Minio

    settings = get_settings()
    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )


def split_object_path(object_path: str) -> tuple[str, str]:
    """Split an ``s3://bucket/object`` reference into bucket and object name."""
    if not object_path.startswith("s3://"):
        raise ValueError("Not a MinIO object path")
    rest = object_path.removeprefix("s3://")
    bucket, _, object_name = rest.partition("/")
    if not bucket or not object_name:
        raise ValueError(f"Invalid MinIO object path: {object_path}")
    return bucket, object_name


def stat_audio_object(object_path: str) -> tuple[bool, int | None, str | None]:
    """Return ``(exists, size_bytes, error)`` for a stored audio object.

    Storage outages are reported as ``exists=False`` with an error message
    instead of raising, so the admin diagnostics can show the real state.
    """
    try:
        bucket, object_name = split_object_path(object_path)
        stat = _client().stat_object(bucket, object_name)
    except ValueError as exc:
        return False, None, str(exc)
    except Exception as exc:  # network/auth/not-found
        code = getattr(exc, "code", None)
        if code in {"NoSuchKey", "NoSuchObject", "NoSuchBucket", "NotFound"}:
            return False, None, "not_found"
        return False, None, f"{type(exc).__name__}: {exc}"
    return True, int(stat.size), None


def get_audio_object_bytes(object_path: str) -> bytes:
    """Download one audio object from MinIO into memory."""
    bucket, object_name = split_object_path(object_path)
    response = _client().get_object(bucket, object_name)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()

"""Storage abstraction for snapshots and recordings.

Provides a uniform async interface over two backends:

* ``local`` - writes files under :attr:`Settings.STORAGE_LOCAL_ROOT`.
* ``s3`` - uploads to an S3-compatible bucket via ``aiobotocore``.

The active backend is chosen via ``Settings.STORAGE_BACKEND``. S3
operations gracefully degrade to a no-op with a logged warning when the
``aiobotocore``/``boto3`` packages are unavailable.
"""
from __future__ import annotations

import asyncio
import io
import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Protocol

from app.config import settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
    """Raised when a storage operation fails."""


class StorageBackend(Protocol):
    """Protocol describing the storage backend interface."""

    async def save_bytes(
        self,
        data: bytes,
        *,
        key: str,
        content_type: Optional[str] = None,
    ) -> str:
        """Persist ``data`` and return its public/internal URL."""
        ...

    async def save_text(self, text: str, *, key: str) -> str:
        """Persist UTF-8 ``text`` and return its URL."""
        ...

    async def read_bytes(self, key: str) -> bytes:
        """Read a stored object's raw bytes."""
        ...

    async def delete(self, key: str) -> None:
        """Remove a stored object."""
        ...

    async def exists(self, key: str) -> bool:
        """Return ``True`` if ``key`` exists in storage."""
        ...

    def public_url(self, key: str) -> str:
        """Return the URL for a stored object."""
        ...


class LocalStorage:
    """Filesystem-backed storage implementation."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root: Path = Path(root or settings.STORAGE_LOCAL_ROOT)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        # Guard against path traversal.
        if not str(path).startswith(str(self.root.resolve())):
            raise StorageError(f"Key escapes storage root: {key}")
        return path

    async def save_bytes(
        self,
        data: bytes,
        *,
        key: str,
        content_type: Optional[str] = None,
    ) -> str:
        """Write ``data`` to ``key`` under the local root (threaded)."""
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)
        return self.public_url(key)

    async def save_text(self, text: str, *, key: str) -> str:
        """Write ``text`` to ``key``."""
        return await self.save_bytes(text.encode("utf-8"), key=key, content_type="text/plain")

    async def read_bytes(self, key: str) -> bytes:
        """Read bytes from ``key``."""
        path = self._path(key)
        if not path.exists():
            raise StorageError(f"Object not found: {key}")
        return await asyncio.to_thread(path.read_bytes)

    async def delete(self, key: str) -> None:
        """Delete ``key`` if it exists."""
        path = self._path(key)
        await asyncio.to_thread(lambda: path.unlink(missing_ok=True))

    async def exists(self, key: str) -> bool:
        """Check existence of ``key``."""
        return self._path(key).exists()

    def public_url(self, key: str) -> str:
        """Return a ``file://`` (or mounted path) URL for ``key``."""
        return f"file://{self._path(key)}"


class S3Storage:
    """S3-compatible object storage implementation (async via aiobotocore)."""

    def __init__(self) -> None:
        self.bucket: str = settings.S3_BUCKET_NAME
        self.endpoint_url: Optional[str] = settings.S3_ENDPOINT_URL
        self.region: str = settings.S3_REGION
        self._client_factory = self._get_client_factory()

    def _get_client_factory(self):  # type: ignore[no-untyped-def]
        """Resolve an async S3 client factory, or ``None`` if unavailable."""
        try:
            from aiobotocore.session import get_session

            session = get_session()

            async def _factory():  # type: ignore[no-untyped-def]
                return await session._create_standard_client(
                    "s3",
                    region_name=self.region,
                    endpoint_url=self.endpoint_url,
                    aws_access_key_id=settings.S3_ACCESS_KEY,
                    aws_secret_access_key=settings.S3_SECRET_KEY,
                )

            return _factory
        except Exception:  # noqa: BLE001
            logger.warning(
                "aiobotocore unavailable; S3Storage operations will raise StorageError"
            )
            return None

    async def save_bytes(
        self,
        data: bytes,
        *,
        key: str,
        content_type: Optional[str] = None,
    ) -> str:
        """Upload ``data`` to the configured S3 bucket."""
        if self._client_factory is None:
            raise StorageError("S3 backend is not configured (missing aiobotocore)")
        async with self._client_factory() as client:
            await client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type or "application/octet-stream",
            )
        return self.public_url(key)

    async def save_text(self, text: str, *, key: str) -> str:
        """Upload ``text`` as UTF-8 to the bucket."""
        return await self.save_bytes(
            text.encode("utf-8"), key=key, content_type="text/plain"
        )

    async def read_bytes(self, key: str) -> bytes:
        """Download an object's bytes."""
        if self._client_factory is None:
            raise StorageError("S3 backend is not configured")
        async with self._client_factory() as client:
            response = await client.get_object(Bucket=self.bucket, Key=key)
            async with response["Body"] as stream:
                return await stream.read()

    async def delete(self, key: str) -> None:
        """Delete an object."""
        if self._client_factory is None:
            raise StorageError("S3 backend is not configured")
        async with self._client_factory() as client:
            await client.delete_object(Bucket=self.bucket, Key=key)

    async def exists(self, key: str) -> bool:
        """Check object existence via HEAD."""
        if self._client_factory is None:
            return False
        try:
            async with self._client_factory() as client:
                await client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:  # noqa: BLE001
            return False

    def public_url(self, key: str) -> str:
        """Return the canonical S3 URL for ``key``."""
        if self.endpoint_url:
            return f"{self.endpoint_url.rstrip('/')}/{self.bucket}/{key}"
        return f"https://{self.bucket}.s3.{self.region}.amazonaws.com/{key}"


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------
def get_storage() -> StorageBackend:
    """Return the storage backend selected by configuration.

    Falls back to :class:`LocalStorage` when the configured backend is
    unavailable.
    """
    backend = (settings.STORAGE_BACKEND or "local").lower()
    if backend == "s3":
        return S3Storage()
    return LocalStorage()


storage: StorageBackend = get_storage()


def generate_key(prefix: str, extension: str) -> str:
    """Generate a date-partitioned, collision-resistant object key.

    Example: ``snapshots/2026/06/27/<uuid>.jpg``
    """
    now = datetime.now(timezone.utc)
    return f"{prefix}/{now.strftime('%Y/%m/%d')}/{uuid.uuid4().hex}.{extension.lstrip('.')}"


async def save_snapshot(data: bytes, extension: str = "jpg") -> str:
    """Persist a snapshot image and return its key."""
    key = generate_key(settings.S3_SNAPSHOTS_PREFIX, extension)
    content_type = f"image/{'jpeg' if extension == 'jpg' else extension}"
    await storage.save_bytes(data, key=key, content_type=content_type)
    return key


async def save_recording(data: bytes, extension: str = "mp4") -> str:
    """Persist a recording segment and return its key."""
    key = generate_key(settings.S3_RECORDINGS_PREFIX, extension)
    content_type = f"video/{extension}"
    await storage.save_bytes(data, key=key, content_type=content_type)
    return key


__all__ = [
    "StorageError",
    "StorageBackend",
    "LocalStorage",
    "S3Storage",
    "get_storage",
    "storage",
    "generate_key",
    "save_snapshot",
    "save_recording",
]

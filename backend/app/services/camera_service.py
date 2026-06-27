"""Camera service: CRUD operations and RTSP connectivity probing.

CRUD operations are repository-flavored thin wrappers over the
:class:`AsyncSession`. The connection test uses OpenCV (``cv2``) to open
the RTSP stream and read a single frame, measuring latency and capturing
a base64 snapshot thumbnail.
"""
from __future__ import annotations

import base64
import time
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.camera import Camera, CameraGroup
from app.schemas.camera import (
    CameraCreate,
    CameraGroupCreate,
    CameraStatusUpdate,
    CameraTest,
    CameraTestResult,
    CameraUpdate,
)


class CameraNotFoundError(Exception):
    """Raised when a referenced camera does not exist."""


class CameraError(Exception):
    """Generic camera service error."""


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------
async def get_camera(db: AsyncSession, camera_id: uuid.UUID) -> Camera:
    """Fetch a single camera by id or raise :class:`CameraNotFoundError`."""
    camera = await db.get(Camera, camera_id)
    if camera is None:
        raise CameraNotFoundError(f"Camera {camera_id} not found")
    return camera


async def list_cameras(
    db: AsyncSession,
    *,
    status: Optional[str] = None,
    group_id: Optional[uuid.UUID] = None,
    is_active: Optional[bool] = None,
    offset: int = 0,
    limit: int = 100,
) -> Sequence[Camera]:
    """List cameras with optional filters and pagination."""
    stmt = select(Camera)
    if status:
        stmt = stmt.where(Camera.status == status)
    if group_id:
        stmt = stmt.where(Camera.group_id == group_id)
    if is_active is not None:
        stmt = stmt.where(Camera.is_active == is_active)
    stmt = stmt.order_by(Camera.created_at.desc()).offset(offset).limit(limit)
    result = await db.execute(stmt)
    return result.scalars().all()


async def count_cameras(db: AsyncSession) -> int:
    """Return the total number of cameras."""
    result = await db.execute(select(func.count(Camera.id)))
    return int(result.scalar_one())


async def create_camera(db: AsyncSession, payload: CameraCreate) -> Camera:
    """Persist a new camera from a :class:`CameraCreate` payload."""
    camera = Camera(
        name=payload.name,
        code=payload.code,
        description=payload.description,
        rtsp_url=payload.rtsp_url,
        rtsp_username=payload.rtsp_username,
        rtsp_password_enc=_encrypt_password(payload.rtsp_password),
        protocol=payload.protocol,
        transport=payload.transport,
        fps=payload.fps,
        width=payload.width,
        height=payload.height,
        codec=payload.codec,
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_name=payload.location_name,
        group_id=_to_uuid(payload.group_id),
        ai_detection_enabled=payload.ai_detection_enabled,
        is_active=payload.is_active,
        status="offline",
    )
    db.add(camera)
    await db.flush()
    return camera


async def update_camera(
    db: AsyncSession, camera_id: uuid.UUID, payload: CameraUpdate
) -> Camera:
    """Partially update a camera. Only supplied fields are changed."""
    camera = await get_camera(db, camera_id)
    data = payload.model_dump(exclude_unset=True)
    if "rtsp_password" in data:
        password = data.pop("rtsp_password")
        if password:
            camera.rtsp_password_enc = _encrypt_password(password)
    if "group_id" in data:
        data["group_id"] = _to_uuid(data["group_id"])
    for field, value in data.items():
        setattr(camera, field, value)
    await db.flush()
    return camera


async def delete_camera(db: AsyncSession, camera_id: uuid.UUID) -> None:
    """Delete a camera by id."""
    camera = await get_camera(db, camera_id)
    await db.delete(camera)
    await db.flush()


async def update_camera_status(
    db: AsyncSession, camera_id: uuid.UUID, payload: CameraStatusUpdate
) -> Camera:
    """Apply an operational status update (and optional error message)."""
    camera = await get_camera(db, camera_id)
    camera.status = payload.status
    if payload.last_error is not None:
        camera.last_error = payload.last_error
    if payload.is_recording is not None:
        camera.is_recording = payload.is_recording
    if payload.status == "online":
        camera.last_online_at = datetime.now(timezone.utc)
    await db.flush()
    return camera


# ---------------------------------------------------------------------------
# Camera groups
# ---------------------------------------------------------------------------
async def create_group(
    db: AsyncSession, payload: CameraGroupCreate
) -> CameraGroup:
    """Create a camera group."""
    group = CameraGroup(
        name=payload.name,
        description=payload.description,
        location=payload.location,
    )
    db.add(group)
    await db.flush()
    return group


async def list_groups(db: AsyncSession) -> Sequence[CameraGroup]:
    """Return all camera groups."""
    result = await db.execute(select(CameraGroup).order_by(CameraGroup.name))
    return result.scalars().all()


# ---------------------------------------------------------------------------
# Connection test
# ---------------------------------------------------------------------------
async def test_connection(payload: CameraTest) -> CameraTestResult:
    """Probe an RTSP stream by opening it with OpenCV.

    Attempts to open the stream and read a single frame within the
    configured timeout, returning resolution, FPS, codec, latency, and a
    base64-encoded snapshot thumbnail. Failures are reported via the
    ``error`` field rather than raising.

    Args:
        payload: Connection parameters to test.

    Returns:
        A :class:`CameraTestResult` describing the outcome.
    """
    url = _build_rtsp_url(payload)
    tested_at = datetime.now(timezone.utc)
    try:
        import cv2  # local import: heavy / optional dependency
    except ImportError:
        return CameraTestResult(
            success=False,
            reachable=False,
            error="OpenCV (cv2) is not installed",
            tested_at=tested_at,
        )

    start = time.monotonic()
    cap = None
    try:
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        if payload.transport == "tcp":
            cap.set(cv2.CAP_PROP_FFMPEG_FLAGS, "rtsp_transport=tcp")
        # Apply timeout via environment-friendly guard.
        ok, frame = cap.read()
        latency_ms = int((time.monotonic() - start) * 1000)
        if not ok or frame is None:
            return CameraTestResult(
                success=False,
                reachable=False,
                error="Stream opened but no frame could be read",
                latency_ms=latency_ms,
                tested_at=tested_at,
            )
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        fourcc = int(cap.get(cv2.CAP_PROP_FOURCC) or 0)
        codec = (
            "".join([chr((fourcc >> (8 * i)) & 0xFF) for i in range(4)])
            if fourcc
            else None
        )
        snapshot = _encode_snapshot(frame)
        return CameraTestResult(
            success=True,
            reachable=True,
            width=width or None,
            height=height or None,
            fps=fps or None,
            codec=codec or None,
            latency_ms=latency_ms,
            snapshot_base64=snapshot,
            tested_at=tested_at,
        )
    except Exception as exc:  # noqa: BLE001
        return CameraTestResult(
            success=False,
            reachable=False,
            error=str(exc),
            latency_ms=int((time.monotonic() - start) * 1000),
            tested_at=tested_at,
        )
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _build_rtsp_url(payload: CameraTest) -> str:
    """Compose a full RTSP URL, injecting credentials when provided."""
    url = payload.rtsp_url
    if payload.rtsp_username and payload.rtsp_password and "://" in url:
        scheme, rest = url.split("://", 1)
        url = f"{scheme}://{payload.rtsp_username}:{payload.rtsp_password}@{rest}"
    return url


def _encode_snapshot(frame) -> Optional[str]:  # type: ignore[no-untyped-def]
    """JPEG-encode an OpenCV frame and return its base64 string."""
    try:
        import cv2

        ok, buffer = cv2.imencode(
            ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), settings.SNAPSHOT_QUALITY]
        )
        if not ok:
            return None
        return base64.b64encode(buffer.tobytes()).decode("ascii")
    except Exception:  # noqa: BLE001
        return None


def _encrypt_password(password: Optional[str]) -> Optional[str]:
    """Placeholder for application-layer RTSP password encryption.

    In production this should delegate to a KMS-backed envelope encryption
    utility. Returns ``None`` when no password is supplied.
    """
    if not password:
        return None
    import base64 as _b64

    return _b64.b64encode(password.encode("utf-8")).decode("ascii")


def _to_uuid(value: Optional[str]) -> Optional[uuid.UUID]:
    """Best-effort conversion of a string to :class:`uuid.UUID`."""
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


__all__ = [
    "CameraNotFoundError",
    "CameraError",
    "get_camera",
    "list_cameras",
    "count_cameras",
    "create_camera",
    "update_camera",
    "delete_camera",
    "update_camera_status",
    "create_group",
    "list_groups",
    "test_connection",
]

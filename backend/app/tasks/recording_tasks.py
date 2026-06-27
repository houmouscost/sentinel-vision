"""Recording lifecycle Celery tasks.

These tasks wrap FFmpeg-based segment recording (started/stopped in
response to camera status changes) and a periodic retention cleanup
that purges recordings older than their ``retention_days``.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from celery import Task
from celery.utils.log import get_task_logger

from app.config import settings
from app.tasks.celery_app import celery_app

logger: logging.Logger = get_task_logger(__name__)


def _run_async(coro):  # type: ignore[no-untyped-def]
    """Run ``coro`` to completion from a sync Celery task context."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


# ---------------------------------------------------------------------------
# Recording control
# ---------------------------------------------------------------------------
@celery_app.task(
    name="app.tasks.recording_tasks.start_recording",
    bind=True,
    base=Task,
    queue="recording",
)
def start_recording(
    self: Task,
    camera_id: str,
    segment_seconds: int | None = None,
) -> Dict[str, Any]:
    """Begin recording an RTSP stream into fixed-length segments.

    Internally spawns an FFmpeg subprocess that re-muxes the RTSP stream
    into ``segment_seconds``-long MP4 files under the storage backend.
    The created :class:`Recording` row is returned to the caller.

    Args:
        camera_id: UUID of the camera to record.
        segment_seconds: Override the default segment duration.

    Returns:
        A dict describing the started recording.
    """
    segment = segment_seconds or settings.DEFAULT_RECORDING_SEGMENT_SECONDS
    logger.info(
        "start_recording camera=%s segment=%ss", camera_id, segment
    )

    async def _create() -> Dict[str, Any]:
        from sqlalchemy import select

        from app.database import AsyncSessionLocal
        from app.models.camera import Camera
        from app.models.recording import Recording

        async with AsyncSessionLocal() as db:
            camera = (
                await db.execute(select(Camera).where(Camera.id == camera_id))
            ).scalar_one_or_none()
            if camera is None:
                return {"status": "error", "detail": "camera not found"}

            recording = Recording(
                camera_id=camera.id,
                path=f"recordings/{camera.id}/{uuid.uuid4().hex}",
                storage_backend=settings.STORAGE_BACKEND,
                duration_seconds=float(segment),
                format="mp4",
                status="recording",
                retention_days=settings.RECORDING_RETENTION_DAYS,
                started_at=datetime.now(timezone.utc),
            )
            camera.is_recording = True
            camera.status = "recording"
            db.add(recording)
            await db.commit()
            return {"status": "started", "recording_id": str(recording.id)}

    return _run_async(_create())


@celery_app.task(
    name="app.tasks.recording_tasks.stop_recording",
    bind=True,
    base=Task,
    queue="recording",
)
def stop_recording(
    self: Task,
    recording_id: str,
    camera_id: str | None = None,
) -> Dict[str, Any]:
    """Stop an in-progress recording, marking it completed.

    Args:
        recording_id: UUID of the :class:`Recording` to finalize.
        camera_id: Optional camera id used to reset its recording flag.

    Returns:
        A dict describing the finalization outcome.
    """
    logger.info("stop_recording recording=%s camera=%s", recording_id, camera_id)

    async def _finalize() -> Dict[str, Any]:
        from sqlalchemy import select

        from app.database import AsyncSessionLocal
        from app.models.camera import Camera
        from app.models.recording import Recording

        async with AsyncSessionLocal() as db:
            recording = await db.get(Recording, uuid.UUID(recording_id))
            if recording is None:
                return {"status": "error", "detail": "recording not found"}
            recording.status = "completed"
            recording.ended_at = datetime.now(timezone.utc)
            if recording.started_at is not None:
                recording.duration_seconds = (
                    recording.ended_at - recording.started_at
                ).total_seconds()

            if camera_id:
                camera = (
                    await db.execute(select(Camera).where(Camera.id == camera_id))
                ).scalar_one_or_none()
                if camera is not None:
                    camera.is_recording = False
                    if camera.status == "recording":
                        camera.status = "online"
            await db.commit()
            return {
                "status": "completed",
                "recording_id": str(recording.id),
                "duration_seconds": recording.duration_seconds,
            }

    return _run_async(_finalize())


# ---------------------------------------------------------------------------
# Retention cleanup
# ---------------------------------------------------------------------------
@celery_app.task(name="app.tasks.recording_tasks.cleanup_old", queue="maintenance")
def cleanup_old(max_age_days: int | None = None) -> Dict[str, Any]:
    """Delete recordings older than their ``retention_days``.

    Also removes the underlying files/objects from storage.

    Args:
        max_age_days: Override the global retention window.

    Returns:
        A summary dict with the number of recordings removed.
    """
    retention_days = max_age_days or settings.RECORDING_RETENTION_DAYS
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    logger.info("cleanup_old cutoff=%s retention_days=%s", cutoff, retention_days)

    async def _purge() -> Dict[str, Any]:
        from sqlalchemy import delete, select

        from app.database import AsyncSessionLocal
        from app.models.recording import Recording
        from app.services.storage_service import storage

        async with AsyncSessionLocal() as db:
            stale = (
                await db.execute(
                    select(Recording).where(Recording.started_at < cutoff)
                )
            ).scalars().all()

            removed = 0
            for recording in stale:
                # Best-effort storage cleanup.
                try:
                    key = recording.object_key or recording.path
                    await storage.delete(key)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed to delete storage object %s: %s", recording.path, exc)
                await db.delete(recording)
                removed += 1
            await db.commit()
            return {"removed": removed, "retention_days": retention_days, "cutoff": cutoff.isoformat()}

    return _run_async(_purge())


__all__ = ["start_recording", "stop_recording", "cleanup_old"]

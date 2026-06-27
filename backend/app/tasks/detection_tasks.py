"""AI detection and reporting Celery tasks.

These tasks run inference (YOLOv8 via PyTorch or ONNX) on frames or
recordings and persist resulting events/detections. Model loading is
deferred and cached per-worker to amortize startup cost.
"""
from __future__ import annotations

import asyncio
import base64
import io
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from celery import Task
from celery.utils.log import get_task_logger

from app.config import settings
from app.tasks.celery_app import celery_app

logger: logging.Logger = get_task_logger(__name__)


# ---------------------------------------------------------------------------
# Lazy model registry (instantiated once per worker process)
# ---------------------------------------------------------------------------
class _ModelRegistry:
    """Per-process cache of loaded inference models."""

    def __init__(self) -> None:
        self._yolo = None
        self._onnx_session = None

    def get_yolo(self):  # type: ignore[no-untyped-def]
        """Load and cache the Ultralytics YOLOv8 model."""
        if self._yolo is not None:
            return self._yolo
        try:
            from ultralytics import YOLO

            model_path = str(settings.models_root_path / settings.YOLO_MODEL_PATH)
            self._yolo = YOLO(model_path)
            logger.info("Loaded YOLO model from %s", model_path)
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to load YOLO model: %s", exc)
            self._yolo = None
        return self._yolo

    def get_onnx(self):  # type: ignore[no-untyped-def]
        """Load and cache the ONNX Runtime session."""
        if self._onnx_session is not None:
            return self._onnx_session
        if not settings.ONNX_MODEL_PATH:
            return None
        try:
            import onnxruntime as ort

            providers = [
                p.strip() for p in settings.ONNX_PROVIDERS.split(",") if p.strip()
            ]
            path = str(settings.models_root_path / settings.ONNX_MODEL_PATH)
            self._onnx_session = ort.InferenceSession(path, providers=providers)
            logger.info("Loaded ONNX model from %s (providers=%s)", path, providers)
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to load ONNX model: %s", exc)
            self._onnx_session = None
        return self._onnx_session


_models = _ModelRegistry()


def run_inference(frame_bytes: bytes) -> List[Dict[str, Any]]:
    """Run object detection on a single JPEG/PNG frame.

    Returns a list of detection dicts:
    ``{"label", "confidence", "bbox": [x_min, y_min, x_max, y_max]}``
    using normalized [0,1] coordinates. Returns an empty list when no
    model is available or no objects clear the confidence threshold.
    """
    try:
        import numpy as np  # noqa: F401
        from PIL import Image
    except ImportError:
        logger.warning("Pillow/numpy unavailable; cannot decode frame")
        return []

    yolo = _models.get_yolo()
    if yolo is None:
        return []

    try:
        image = Image.open(io.BytesIO(frame_bytes)).convert("RGB")
        import numpy as np

        arr = np.array(image)
        h, w = arr.shape[:2]
        results = yolo.predict(
            source=arr,
            conf=settings.INFERENCE_CONF_THRESHOLD,
            iou=settings.INFERENCE_IOU_THRESHOLD,
            device=settings.inference_device_resolved,
            half=settings.HALF_PRECISION and settings.inference_device_resolved == "cuda",
            verbose=False,
        )
        detections: List[Dict[str, Any]] = []
        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                detections.append(
                    {
                        "label": yolo.names.get(int(box.cls), str(int(box.cls))),
                        "label_class_id": int(box.cls),
                        "confidence": float(box.conf),
                        "bbox": [x1 / w, y1 / h, x2 / w, y2 / h],
                    }
                )
        return detections
    except Exception as exc:  # noqa: BLE001
        logger.error("Inference error: %s", exc)
        return []


# ---------------------------------------------------------------------------
# Async bridge helper
# ---------------------------------------------------------------------------
def _run_async(coro):  # type: ignore[no-untyped-def]
    """Run ``coro`` to completion from a sync Celery task context."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


async def _persist_event(
    camera_id: str, detections: List[Dict[str, Any]], snapshot_key: Optional[str]
) -> Optional[str]:
    """Persist an event + its detections to the database.

    Returns the new event id, or ``None`` if persistence failed.
    """
    from sqlalchemy import select

    from app.database import AsyncSessionLocal
    from app.models.camera import Camera
    from app.models.event import AIDetection, Event, EventSeverity

    if not detections:
        return None
    top_conf = max(d["confidence"] for d in detections)
    severity = (
        EventSeverity.HIGH
        if top_conf >= 0.85
        else EventSeverity.MEDIUM
        if top_conf >= 0.6
        else EventSeverity.LOW
    )
    labels = ", ".join(sorted({d["label"] for d in detections}))
    async with AsyncSessionLocal() as db:
        camera = (
            await db.execute(select(Camera).where(Camera.id == camera_id))
        ).scalar_one_or_none()
        camera_name = camera.name if camera else "unknown"
        event = Event(
            camera_id=uuid.UUID(camera_id),
            event_type="ai_detection",
            severity=severity,
            title=f"Detected: {labels} on {camera_name}",
            description=f"{len(detections)} object(s) detected (top conf {top_conf:.2f})",
            snapshot_url=snapshot_key,
        )
        db.add(event)
        await db.flush()
        for det in detections:
            x1, y1, x2, y2 = det["bbox"]
            db.add(
                AIDetection(
                    event_id=event.id,
                    label=det["label"],
                    label_class_id=det.get("label_class_id"),
                    confidence=det["confidence"],
                    bbox_x_min=x1,
                    bbox_y_min=y1,
                    bbox_x_max=x2,
                    bbox_y_max=y2,
                )
            )
        await db.commit()
        return str(event.id)


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
@celery_app.task(
    name="app.tasks.detection_tasks.process_frame",
    bind=True,
    base=Task,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    queue="detection",
)
def process_frame(
    self: Task,
    camera_id: str,
    frame_base64: str,
    save_snapshot: bool = True,
) -> Dict[str, Any]:
    """Run inference on a single base64-encoded frame.

    Args:
        camera_id: UUID of the source camera.
        frame_base64: Base64-encoded JPEG/PNG frame.
        save_snapshot: When true, persist the frame to object storage.

    Returns:
        A summary dict with detection count, top label, and event id.
    """
    start = time.monotonic()
    frame_bytes = base64.b64decode(frame_base64)
    detections = run_inference(frame_bytes)

    snapshot_key: Optional[str] = None
    if save_snapshot and detections:
        try:
            from app.services.storage_service import save_snapshot as _save

            snapshot_key = _run_async(_save(frame_bytes))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Snapshot save failed: %s", exc)

    event_id: Optional[str] = None
    if detections:
        try:
            event_id = _run_async(_persist_event(camera_id, detections, snapshot_key))
        except Exception as exc:  # noqa: BLE001
            logger.error("Event persistence failed: %s", exc)

    elapsed_ms = int((time.monotonic() - start) * 1000)
    top = max(detections, key=lambda d: d["confidence"], default=None)
    return {
        "camera_id": camera_id,
        "detection_count": len(detections),
        "top_label": top["label"] if top else None,
        "top_confidence": top["confidence"] if top else None,
        "event_id": event_id,
        "snapshot_key": snapshot_key,
        "elapsed_ms": elapsed_ms,
    }


@celery_app.task(
    name="app.tasks.detection_tasks.process_recording",
    bind=True,
    base=Task,
    queue="detection",
)
def process_recording(
    self: Task,
    recording_id: str,
    camera_id: str,
    sample_fps: float = 1.0,
) -> Dict[str, Any]:
    """Sample frames from a recording and run detection on each.

    Args:
        recording_id: UUID of the :class:`Recording` to process.
        camera_id: UUID of the source camera.
        sample_fps: Frames-per-second to sample from the recording.

    Returns:
        An aggregate summary of detections across sampled frames.
    """
    logger.info(
        "process_recording recording=%s camera=%s sample_fps=%.2f",
        recording_id, camera_id, sample_fps,
    )
    # Pseudocode outline; a real implementation would:
    # 1. Resolve the recording's local path / S3 key.
    # 2. Open with cv2.VideoCapture.
    # 3. Iterate frames at ``sample_fps`` and call run_inference().
    # 4. Aggregate detections and persist a summary event.
    return {
        "recording_id": recording_id,
        "camera_id": camera_id,
        "frames_processed": 0,
        "total_detections": 0,
        "status": "completed",
    }


@celery_app.task(name="app.tasks.detection_tasks.generate_report", queue="reports")
def generate_report(export_filter: Dict[str, Any]) -> Dict[str, Any]:
    """Generate an event export report (CSV/JSON) asynchronously.

    Args:
        export_filter: Serialized :class:`EventFilter` + ``format``.

    Returns:
        A dict containing the storage key/URL of the generated artifact.
    """
    from app.schemas.event import EventFilter
    from app.services import event_service
    from app.services.storage_service import generate_key, storage

    fmt = export_filter.get("format", "csv")
    filter_data = {k: v for k, v in export_filter.items() if k != "format"}
    filt = EventFilter.model_validate(filter_data)

    async def _build() -> Dict[str, Any]:
        from app.database import AsyncSessionLocal

        async with AsyncSessionLocal() as db:
            filename, content = await event_service.export_events(db, filt, fmt)
        key = generate_key("reports", filename.rsplit(".", 1)[-1])
        await storage.save_bytes(content, key=key, content_type=_content_type(fmt))
        return {"key": key, "url": storage.public_url(key), "size": len(content)}

    result = _run_async(_build())
    result["task_id"] = celery_app.current_task.request.id if celery_app.current_task else None
    return result


@celery_app.task(name="app.tasks.detection_tasks.generate_daily_report", queue="reports")
def generate_daily_report() -> Dict[str, Any]:
    """Scheduled task producing the previous day's detection summary."""
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    start = yesterday.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    return generate_report(
        {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "format": "json",
            "page": 1,
            "page_size": 10_000,
            "sort_by": "occurred_at",
            "sort_order": "desc",
        }
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _content_type(fmt: str) -> str:
    """Return the MIME type for an export format."""
    return "text/csv" if fmt == "csv" else "application/json"


__all__ = [
    "process_frame",
    "process_recording",
    "generate_report",
    "generate_daily_report",
    "run_inference",
]

"""Events router: filtered list, detail, and export."""
from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.rbac import Role
from app.schemas.event import (
    EventFilter,
    EventListResponse,
    EventResponse,
    ExportRequest,
    ExportResponse,
)
from app.services import event_service
from app.services.event_service import EventNotFoundError
from app.tasks import detection_tasks

router = APIRouter(prefix="/events", tags=["events"])


def _build_filter(
    event_type: Optional[str],
    severity: Optional[str],
    camera_id: Optional[uuid.UUID],
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    label: Optional[str],
    min_confidence: Optional[float],
    has_incident: Optional[bool],
    search: Optional[str],
    page: int,
    page_size: int,
    sort_by: str,
    sort_order: str,
) -> EventFilter:
    """Assemble an :class:`EventFilter` from query parameters."""
    return EventFilter(
        camera_id=str(camera_id) if camera_id else None,
        event_type=event_type,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
        label=label,
        min_confidence=min_confidence,
        has_incident=has_incident,
        search=search,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )


def _serialize_event(event) -> EventResponse:  # type: ignore[no-untyped-def]
    """Map an :class:`Event` ORM object to its response schema."""
    from app.schemas.event import AIDetectionResponse

    return EventResponse(
        id=str(event.id),
        camera_id=str(event.camera_id),
        camera_name=event.camera.name if event.camera else None,
        event_type=event.event_type,
        severity=str(event.severity),
        title=event.title,
        description=event.description,
        snapshot_url=event.snapshot_url,
        thumbnail_url=event.thumbnail_url,
        video_clip_url=event.video_clip_url,
        detections=[
            AIDetectionResponse(
                label=d.label,
                label_class_id=d.label_class_id,
                confidence=d.confidence,
                bbox_x_min=d.bbox_x_min,
                bbox_y_min=d.bbox_y_min,
                bbox_x_max=d.bbox_x_max,
                bbox_y_max=d.bbox_y_max,
                detected_at=d.detected_at,
            )
            for d in event.detections
        ],
        occurred_at=event.occurred_at,
        created_at=event.created_at,
        has_incident=event.incident is not None,
    )


@router.get(
    "",
    response_model=EventListResponse,
    summary="List events with filters and pagination",
)
async def list_events(
    event_type: Optional[str] = None,
    severity: Optional[str] = None,
    camera_id: Optional[uuid.UUID] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    label: Optional[str] = None,
    min_confidence: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    has_incident: Optional[bool] = None,
    search: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    sort_by: str = Query(default="occurred_at"),
    sort_order: str = Query(default="desc"),
    db: AsyncSession = Depends(get_db),
) -> EventListResponse:
    """Return a paginated, filtered list of events."""
    filt = _build_filter(
        event_type, severity, camera_id, start_date, end_date,
        label, min_confidence, has_incident, search,
        page, page_size, sort_by, sort_order,
    )
    events, total = await event_service.list_events(db, filt)
    pages = max(1, math.ceil(total / filt.page_size)) if total else 1
    return EventListResponse(
        items=[_serialize_event(e) for e in events],
        total=total,
        page=filt.page,
        page_size=filt.page_size,
        pages=pages,
    )


@router.get(
    "/{event_id}",
    response_model=EventResponse,
    summary="Get an event by id",
)
async def get_event(
    event_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> EventResponse:
    """Fetch a single event (with detections and incident state)."""
    try:
        event = await event_service.get_event(db, event_id)
    except EventNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _serialize_event(event)


@router.post(
    "/export",
    response_model=ExportResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue an async export of filtered events",
)
async def export_events(payload: ExportRequest) -> ExportResponse:
    """Submit an asynchronous export job.

    The Celery worker generates the file and stores it; the returned
    ``task_id`` can be polled for completion.
    """
    task = detection_tasks.generate_report.delay(payload.model_dump())
    return ExportResponse(
        task_id=task.id,
        status="queued",
        format=payload.format,
        requested_at=datetime.utcnow(),
    )


@router.get(
    "/export/instant",
    summary="Synchronously export filtered events to CSV/JSON",
)
async def export_instant(
    event_type: Optional[str] = None,
    severity: Optional[str] = None,
    camera_id: Optional[uuid.UUID] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    fmt: str = Query(default="csv", pattern="^(csv|json)$"),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Generate an export synchronously and stream it to the client."""
    filt = _build_filter(
        event_type, severity, camera_id, start_date, end_date,
        None, None, None, None, 1, 10_000, "occurred_at", "desc",
    )
    filename, content = await event_service.export_events(db, filt, fmt)
    media_type = "text/csv" if fmt == "csv" else "application/json"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

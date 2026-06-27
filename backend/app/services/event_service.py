"""Event service: filtered queries, pagination, and exports."""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.camera import Camera
from app.models.event import AIDetection, Event, Incident
from app.schemas.event import EventFilter


class EventNotFoundError(Exception):
    """Raised when an event cannot be located."""


async def get_event(db: AsyncSession, event_id: uuid.UUID) -> Event:
    """Fetch an event by id (with eager-loaded camera + detections)."""
    stmt = (
        select(Event)
        .where(Event.id == event_id)
        .options()  # relationships are selectin-loaded by default
    )
    result = await db.execute(stmt)
    event: Optional[Event] = result.scalar_one_or_none()
    if event is None:
        raise EventNotFoundError(f"Event {event_id} not found")
    return event


def _build_filter_query(filt: EventFilter):  # type: ignore[no-untyped-def]
    """Build the SQLAlchemy ``where`` clause from an :class:`EventFilter`."""
    conditions: List[Any] = []
    if filt.camera_id:
        conditions.append(Event.camera_id == filt.camera_id)
    if filt.event_type:
        conditions.append(Event.event_type == filt.event_type)
    if filt.severity:
        conditions.append(Event.severity == filt.severity)
    if filt.start_date:
        conditions.append(Event.occurred_at >= filt.start_date)
    if filt.end_date:
        conditions.append(Event.occurred_at <= filt.end_date)
    if filt.has_incident is not None:
        subq = select(Incident.event_id).where(Incident.event_id == Event.id)
        if filt.has_incident:
            conditions.append(subq.exists())
        else:
            conditions.append(~subq.exists())
    if filt.search:
        conditions.append(Event.title.ilike(f"%{filt.search}%"))
    if filt.label or filt.min_confidence is not None:
        det_subq = select(AIDetection.event_id).where(
            AIDetection.event_id == Event.id
        )
        if filt.label:
            det_subq = det_subq.where(AIDetection.label == filt.label)
        if filt.min_confidence is not None:
            det_subq = det_subq.where(AIDetection.confidence >= filt.min_confidence)
        conditions.append(det_subq.exists())
    return and_(*conditions) if conditions else None


async def list_events(
    db: AsyncSession, filt: EventFilter
) -> Tuple[Sequence[Event], int]:
    """Return a page of events matching ``filt`` along with the total count.

    Args:
        db: Async session.
        filt: Filter + pagination parameters.

    Returns:
        A tuple of ``(events, total)``.
    """
    where_clause = _build_filter_query(filt)

    count_stmt = select(func.count(Event.id))
    if where_clause is not None:
        count_stmt = count_stmt.where(where_clause)
    total = int((await db.execute(count_stmt)).scalar_one())

    sort_column = getattr(Event, filt.sort_by, Event.occurred_at)
    order = sort_column.desc() if filt.sort_order == "desc" else sort_column.asc()
    stmt = select(Event).order_by(order)
    if where_clause is not None:
        stmt = stmt.where(where_clause)
    stmt = stmt.offset((filt.page - 1) * filt.page_size).limit(filt.page_size)
    result = await db.execute(stmt)
    return result.scalars().all(), total


async def create_event(db: AsyncSession, **kwargs: Any) -> Event:
    """Insert a new event record from keyword arguments."""
    event = Event(**kwargs)
    db.add(event)
    await db.flush()
    return event


async def count_events_by_severity(db: AsyncSession) -> Dict[str, int]:
    """Aggregate event counts grouped by severity."""
    stmt = select(Event.severity, func.count(Event.id)).group_by(Event.severity)
    result = await db.execute(stmt)
    return {str(sev): int(count) for sev, count in result.all()}


async def events_to_rows(events: Sequence[Event]) -> List[Dict[str, Any]]:
    """Flatten events (with detections) into JSON-serializable dicts."""
    rows: List[Dict[str, Any]] = []
    for event in events:
        rows.append(
            {
                "id": str(event.id),
                "camera_id": str(event.camera_id),
                "event_type": event.event_type,
                "severity": str(event.severity),
                "title": event.title,
                "description": event.description,
                "snapshot_url": event.snapshot_url,
                "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
                "detections": [
                    {
                        "label": d.label,
                        "confidence": d.confidence,
                        "bbox": [d.bbox_x_min, d.bbox_y_min, d.bbox_x_max, d.bbox_y_max],
                    }
                    for d in event.detections
                ],
            }
        )
    return rows


def serialize_csv(rows: List[Dict[str, Any]]) -> str:
    """Serialize event rows to a CSV string."""
    if not rows:
        return ""
    flat_fields = [
        "id",
        "camera_id",
        "event_type",
        "severity",
        "title",
        "occurred_at",
        "snapshot_url",
    ]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=flat_fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k) for k in flat_fields})
    return output.getvalue()


async def export_events(
    db: AsyncSession, filt: EventFilter, fmt: str = "csv"
) -> Tuple[str, bytes]:
    """Export all events matching ``filt`` to the requested format.

    Pagination on the filter is ignored; the full result set is exported.

    Returns:
        ``(filename, content_bytes)``.
    """
    export_filter = filt.model_copy(update={"page": 1, "page_size": 10_000})
    events, _ = await list_events(db, export_filter)
    rows = await events_to_rows(events)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    if fmt == "json":
        filename = f"events_export_{timestamp}.json"
        content = json.dumps(rows, indent=2, default=str).encode("utf-8")
    else:
        filename = f"events_export_{timestamp}.csv"
        content = serialize_csv(rows).encode("utf-8")
    return filename, content


__all__ = [
    "EventNotFoundError",
    "get_event",
    "list_events",
    "create_event",
    "count_events_by_severity",
    "events_to_rows",
    "serialize_csv",
    "export_events",
]
